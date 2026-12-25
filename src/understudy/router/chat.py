"""The router's endpoint: the trained step goes through the student, the rest passes on."""

import time
from dataclasses import dataclass
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse

from understudy.calls import OTHER_STEP, TRAINED_STEP
from understudy.jobs.base import Job
from understudy.models.base import ModelError
from understudy.paths import calls_path
from understudy.router.modes import Routed, Router
from understudy.router.passthrough import Passthrough, plain_text, readable_messages, relay
from understudy.router.schemas import (
    ChatChoice,
    ChatChunk,
    ChatCompletion,
    ChatRequest,
    ChatUsage,
    ChunkChoice,
    RoutingInfo,
    WireMessage,
)
from understudy.router.state import AppState, get_state
from understudy.schemas import Trace
from understudy.traces import append_jsonl

routes = APIRouter()
# Requests with any other x-understudy-run header are tests, such as a replay.
LIVE_RUN = "live"
OPENAI_PATH = "/v1/chat/completions"


@dataclass(frozen=True)
class Prompts:
    """The two messages of a call to the trained step."""

    system: str
    user: str


def trained_step(job: Job, body: ChatRequest) -> Prompts | None:
    """The prompts if this call is the step the student learned, or None for any other step.

    It must be one question with the trained prompt. A small model cannot do anything else.
    """
    if body.tools:
        return None
    messages = list(body.messages)
    system = job.system_prompt()
    if messages[0].get("role") == "system":
        sent = plain_text(messages.pop(0).get("content"))
        if sent is None or sent.strip() != system.strip():
            return None
    elif not job.request:
        return None
    if len(messages) != 1 or messages[0].get("role") != "user":
        return None
    user = plain_text(messages[0].get("content"))
    if user is None or not user.startswith(job.request):
        return None
    return Prompts(system=system, user=user)


@routes.post(OPENAI_PATH, response_model=None)
async def chat_completions(body: ChatRequest, request: Request) -> ChatCompletion | Response:
    """Answer an OpenAI-style chat request, and log what the router did."""
    state = get_state(request)
    if state.router is None or state.passthrough is None:
        raise HTTPException(503, "This server runs the demo only; the router is switched off.")
    run_id = request.headers.get("x-understudy-run", LIVE_RUN)
    prompts = trained_step(state.job, body)
    if prompts is None:
        return await pass_on(state, state.passthrough, state.router, body, run_id)
    try:
        routed = await state.router.route(prompts.system, prompts.user, run_id)
    except ModelError as error:
        raise HTTPException(502, f"The big model failed: {error}") from error
    completion = to_completion(routed, state.router)
    trace = Trace(
        trace_id=routed.info.request_id,
        model=completion.model,
        input=state.job.input_text(prompts.user),
        output=routed.response.text,
        latency_ms=routed.info.latency_ms,
        input_tokens=routed.response.input_tokens,
        output_tokens=routed.response.output_tokens,
        cost_usd=routed.info.cost_usd,
        metadata={"step": TRAINED_STEP},
    )
    record(state, routed.info, trace)
    if body.stream:
        wants_usage = bool((body.stream_options or {}).get("include_usage"))
        return Response(as_stream(completion, wants_usage), media_type="text/event-stream")
    return completion


async def pass_on(
    state: AppState, passthrough: Passthrough, router: Router, body: ChatRequest, run_id: str
) -> Response:
    """Send another step to the big model and hand back its reply, errors included."""
    started = time.perf_counter()
    try:
        upstream = await passthrough.send(body)
    except httpx.HTTPError as error:
        raise HTTPException(502, f"The big model could not be reached: {error}") from error

    def on_finished(parts: list[dict[str, Any]]) -> None:
        reply = passthrough.read_reply(parts)
        info = RoutingInfo(
            run_id=run_id,
            mode=router.mode,
            trained_step=False,
            served_by="big",
            latency_ms=round((time.perf_counter() - started) * 1000),
            cost_usd=reply.cost_usd,
        )
        trace = Trace(
            trace_id=info.request_id,
            model=passthrough.name,
            input=readable_messages(body.messages),
            output=reply.text,
            latency_ms=info.latency_ms,
            input_tokens=reply.input_tokens,
            output_tokens=reply.output_tokens,
            cost_usd=reply.cost_usd,
            metadata={"step": OTHER_STEP},
        )
        record(state, info, trace)

    content_type = upstream.headers.get("content-type", "application/json")
    if body.stream and upstream.is_success:
        wants_usage = bool((body.stream_options or {}).get("include_usage"))
        lines = relay(upstream, wants_usage, on_finished)
        return StreamingResponse(lines, media_type=content_type)
    try:
        content = await upstream.aread()
    except httpx.HTTPError as error:
        raise HTTPException(502, f"The big model stopped halfway: {error}") from error
    finally:
        await upstream.aclose()
    if upstream.is_success:
        on_finished([upstream.json()])
    headers = {}
    if "retry-after" in upstream.headers:
        headers["retry-after"] = upstream.headers["retry-after"]
    return Response(content, upstream.status_code, headers, media_type=content_type)


def record(state: AppState, info: RoutingInfo, trace: Trace) -> None:
    """Log what the router did, and keep the question and answer of a live call."""
    append_jsonl(state.config.pipeline.runs_dir / "router" / "requests.jsonl", info)
    if state.config.router.save_calls and info.run_id == LIVE_RUN:
        append_jsonl(calls_path(state.config), trace)


def to_completion(routed: Routed, router: Router) -> ChatCompletion:
    """Wrap the served answer in the OpenAI response shape."""
    response = routed.response
    served_model = router.student if routed.info.served_by == "student" else router.big
    return ChatCompletion(
        id=f"chatcmpl-{routed.info.request_id}",
        created=int(time.time()),
        model=served_model.name,
        choices=[ChatChoice(message=WireMessage(role="assistant", content=response.text))],
        usage=ChatUsage(
            prompt_tokens=response.input_tokens,
            completion_tokens=response.output_tokens,
            total_tokens=response.input_tokens + response.output_tokens,
        ),
        understudy=routed.info,
    )


def as_stream(completion: ChatCompletion, wants_usage: bool) -> str:
    """The same answer in the streaming format, in one piece.

    It cannot be sent word by word: the checker must see the whole answer before it is served.
    """
    message = completion.choices[0].message
    shared = {"id": completion.id, "created": completion.created, "model": completion.model}
    chunks = [
        ChatChunk(**shared, choices=[ChunkChoice(delta=message)]),
        ChatChunk(
            **shared,
            choices=[ChunkChoice(finish_reason="stop")],
            understudy=completion.understudy,
        ),
    ]
    if wants_usage:
        chunks.append(ChatChunk(**shared, choices=[], usage=completion.usage))
    lines = [f"data: {chunk.model_dump_json(exclude_none=True)}\n\n" for chunk in chunks]
    return "".join(lines) + "data: [DONE]\n\n"
