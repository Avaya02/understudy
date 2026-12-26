"""The demo page's try-it box: run only the student and the checker, never the big model."""

import json
import logging
import time
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import JsonValue

from understudy.models.base import ModelError, ModelResponse
from understudy.router.demo import make_answer
from understudy.router.modes import try_call
from understudy.router.schemas import ModelAnswer, Sample, SampleSummary, TryRequest, TryResult
from understudy.router.state import AppState, get_state

routes = APIRouter()
logger = logging.getLogger(__name__)
# The real reason names internal hosts, so it goes to the server log, not to the visitor.
STUDENT_DOWN = "The student model is not answering right now. Try again soon."


@routes.get("/api/samples")
async def samples(request: Request) -> list[SampleSummary]:
    """The invoices a visitor can pick from."""
    summaries = []
    for sample in get_state(request).samples.values():
        summary = SampleSummary(
            id=sample.id,
            layout_id=sample.layout_id,
            text=sample.text,
            known_failure=sample.known_failure,
        )
        summaries.append(summary)
    return summaries


@routes.post("/api/try")
async def try_student(body: TryRequest, request: Request) -> TryResult:
    """The student's answer to a sample or pasted text, in one piece."""
    state = get_state(request)
    text, sample = requested_text(state, body)
    if sample and not body.live and sample.id in state.sample_answers:
        saved = state.sample_answers[sample.id].model_copy(update={"cached": True})
        return to_result(state, text, sample, saved)
    refuse_if_too_many(state, request)
    prompts = state.job.system_prompt(), state.job.user_prompt(text)
    response, error = await try_call(state.student, *prompts)
    if response is None:
        logger.warning("Student call failed: %s", error)
        raise HTTPException(503, STUDENT_DOWN)
    return to_result(state, text, sample, check_answer(state, text, sample, response))


@routes.post("/api/try/stream")
async def try_student_live(body: TryRequest, request: Request) -> StreamingResponse:
    """The same, but sent as it is written: one JSON object per line.

    {"text": ...} for each piece, then {"result": ...} once it is checked, or {"error": ...}.
    """
    state = get_state(request)
    text, sample = requested_text(state, body)
    refuse_if_too_many(state, request)
    # Proxies may hold a reply back to compress or buffer it. These two headers ask them not to.
    headers = {"content-encoding": "identity", "x-accel-buffering": "no"}
    lines = live_lines(state, text, sample)
    return StreamingResponse(lines, media_type="application/x-ndjson", headers=headers)


async def live_lines(state: AppState, text: str, sample: Sample | None) -> AsyncIterator[str]:
    """Each piece of the answer as the student writes it, then the checked answer."""
    started = time.perf_counter()
    written = ""
    try:
        async for piece in state.student.astream(
            state.job.system_prompt(), state.job.user_prompt(text)
        ):
            written += piece
            yield to_line("text", piece)
    except ModelError as error:
        logger.warning("Student call failed: %s", error)
        yield to_line("error", STUDENT_DOWN)
        return
    latency_ms = round((time.perf_counter() - started) * 1000)
    # The page shows no token counts, and the student costs nothing per call.
    response = ModelResponse(written, 0, 0, latency_ms, 0.0)
    result = to_result(state, text, sample, check_answer(state, text, sample, response))
    yield to_line("result", result.model_dump(mode="json"))


def to_line(kind: str, value: JsonValue) -> str:
    """One event of the stream."""
    return json.dumps({kind: value}) + "\n"


def requested_text(state: AppState, body: TryRequest) -> tuple[str, Sample | None]:
    """The invoice to read, and the sample it belongs to, if any."""
    sample = state.samples.get(body.sample_id) if body.sample_id else None
    if body.sample_id and sample is None:
        raise HTTPException(404, f"No sample with id {body.sample_id}.")
    text = sample.text if sample else (body.text or "").strip()
    if not text:
        raise HTTPException(422, "Pick a sample or paste some invoice text.")
    return text, sample


def refuse_if_too_many(state: AppState, request: Request) -> None:
    """Limit how often one visitor may run the model. Saved answers are free, so not counted."""
    caller = request.client.host if request.client else "unknown"
    if not state.limiter.allow(caller):
        raise HTTPException(429, "Too many tries. Wait a minute and try again.")


def check_answer(
    state: AppState, text: str, sample: Sample | None, response: ModelResponse
) -> ModelAnswer:
    """Check the student's live answer, and keep it as the sample's newest one."""
    label = state.config.get_model(state.student.name).label
    expected = state.job.answer_model.model_validate(sample.answer) if sample else None
    answer = make_answer(
        state.job, label, state.student.name, response, text, expected, cached=False
    )
    if sample:
        state.sample_answers[sample.id] = answer
    return answer


def to_result(state: AppState, text: str, sample: Sample | None, answer: ModelAnswer) -> TryResult:
    """The student's answer, beside the other models' saved ones when it is a sample."""
    others = []
    if sample:
        others = [saved for saved in sample.saved_answers if saved.model != state.student.name]
    return TryResult(
        text=text, student=answer, comparisons=others, answer=sample.answer if sample else None
    )
