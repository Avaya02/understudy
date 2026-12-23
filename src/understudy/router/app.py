"""The HTTP server: an OpenAI-compatible endpoint that routes requests, and the demo page's API."""

import logging
import time
from dataclasses import dataclass, field

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from understudy.config import Config
from understudy.console.build import load_console
from understudy.console.schemas import ConsoleData
from understudy.jobs.base import Job, load_job
from understudy.models.base import AsyncModelClient, ModelError
from understudy.report import load_latest_report
from understudy.router.demo import RateLimiter, load_samples, make_answer
from understudy.router.modes import Routed, Router, try_call
from understudy.router.replay import load_latest_stats
from understudy.router.schemas import (
    ChatChoice,
    ChatCompletion,
    ChatRequest,
    ChatUsage,
    DemoReport,
    ModelAnswer,
    RouterStats,
    Sample,
    SampleSummary,
    TryRequest,
    TryResult,
    WireMessage,
)
from understudy.traces import append_jsonl

routes = APIRouter()
logger = logging.getLogger(__name__)


@dataclass
class AppState:
    """What every request handler needs, made once when the server starts."""

    config: Config
    job: Job
    student: AsyncModelClient
    router: Router | None  # None on the public demo, so it can never spend big-model credits
    limiter: RateLimiter
    samples: dict[str, Sample] = field(default_factory=dict)
    # The student's answers to samples: saved ones first, then any newer live ones.
    sample_answers: dict[str, ModelAnswer] = field(default_factory=dict)


def get_state(request: Request) -> AppState:
    return request.app.state.understudy


@routes.get("/health")
async def health(request: Request) -> dict[str, str]:
    """Liveness check for Docker and the deploy platform."""
    router = get_state(request).router
    if router is None:
        return {"status": "ok", "mode": "demo-only"}
    student = "paused by the safety switch" if router.student_paused else "ok"
    return {"status": "ok", "mode": router.mode.value, "student": student}


@routes.post("/v1/chat/completions")
async def chat_completions(body: ChatRequest, request: Request) -> ChatCompletion:
    """Answer an OpenAI-style chat request through the router, and log what it did."""
    state = get_state(request)
    if state.router is None:
        raise HTTPException(503, "This server runs the demo only; the router is switched off.")
    system_prompt = state.job.system_prompt()
    user_prompt = ""
    for message in body.messages:
        if message.role == "system":
            system_prompt = message.content
        if message.role == "user":
            user_prompt = message.content
    if not user_prompt:
        raise HTTPException(422, "The request needs a user message with the input text.")
    run_id = request.headers.get("x-understudy-run", "live")
    try:
        routed = await state.router.route(system_prompt, user_prompt, run_id)
    except ModelError as error:
        raise HTTPException(502, f"The big model failed: {error}") from error
    append_jsonl(state.config.pipeline.runs_dir / "router" / "requests.jsonl", routed.info)
    return to_completion(routed, state.router)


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


@routes.get("/api/report/latest")
async def latest_report(request: Request) -> DemoReport:
    """The newest report card, with each model's display name."""
    config = get_state(request).config
    report = load_latest_report(config.pipeline.runs_dir)
    if report is None:
        raise HTTPException(404, "No report card yet. Run: understudy report")
    labels = {name: settings.label for name, settings in config.models.items()}
    return DemoReport(report=report, labels=labels)


@routes.get("/api/router/stats")
async def router_stats(request: Request) -> RouterStats:
    """What the router did in the last replay."""
    stats = load_latest_stats(get_state(request).config.pipeline.runs_dir / "router" / "replays")
    if stats is None:
        raise HTTPException(404, "No replay yet. Run: understudy replay")
    return stats


@routes.get("/api/console")
async def console(request: Request) -> ConsoleData:
    """What the loop has done so far: models, agent runs, failures, gates and alerts."""
    data = load_console(get_state(request).config.pipeline.runs_dir / "demo")
    if data is None:
        raise HTTPException(404, "No console snapshot yet. Run: understudy demo-export")
    return data


@routes.get("/api/samples")
async def samples(request: Request) -> list[SampleSummary]:
    """The held-out invoices a visitor can pick from."""
    return [
        SampleSummary(id=sample.id, layout_id=sample.layout_id, text=sample.text)
        for sample in get_state(request).samples.values()
    ]


@routes.post("/api/try")
async def try_student(body: TryRequest, request: Request) -> TryResult:
    """Run only the student and the checker on a sample or pasted text. Never the big model."""
    state = get_state(request)
    caller = request.client.host if request.client else "unknown"
    if not state.limiter.allow(caller):
        raise HTTPException(429, "Too many tries. Wait a minute and try again.")
    sample = state.samples.get(body.sample_id) if body.sample_id else None
    if body.sample_id and sample is None:
        raise HTTPException(404, f"No sample with id {body.sample_id}.")
    text = sample.text if sample else (body.text or "").strip()
    if not text:
        raise HTTPException(422, "Pick a sample or paste some invoice text.")
    student_answer = await student_answer_for(state, text, sample, body.live)
    return TryResult(
        text=text,
        student=student_answer,
        comparisons=other_answers(sample, state.student.name) if sample else [],
        answer=sample.answer if sample else None,
    )


def other_answers(sample: Sample, student: str) -> list[ModelAnswer]:
    """The saved answers of every model except the student."""
    return [answer for answer in sample.saved_answers if answer.model != student]


def saved_student_answers(samples: dict[str, Sample], student: str) -> dict[str, ModelAnswer]:
    """The student's saved answer to each sample that has one."""
    answers = {}
    for sample in samples.values():
        for answer in sample.saved_answers:
            if answer.model == student:
                answers[sample.id] = answer
    return answers


async def student_answer_for(
    state: AppState, text: str, sample: Sample | None, live: bool
) -> ModelAnswer:
    """The student's checked answer. Samples use a saved answer unless a live run is asked for."""
    if sample and not live and sample.id in state.sample_answers:
        return state.sample_answers[sample.id].model_copy(update={"cached": True})
    response, error = await try_call(
        state.student, state.job.system_prompt(), state.job.user_prompt(text)
    )
    if response is None:
        # The reason names internal hosts, so it goes to the server log, not to the visitor.
        logger.warning("Student call failed: %s", error)
        raise HTTPException(503, "The student model is not answering right now. Try again soon.")
    label = state.config.get_model(state.student.name).label
    expected = state.job.answer_model.model_validate(sample.answer) if sample else None
    answer = make_answer(
        state.job, label, state.student.name, response, text, expected, cached=False
    )
    if sample:
        state.sample_answers[sample.id] = answer
    return answer


def create_app(config: Config, student: AsyncModelClient, router: Router | None) -> FastAPI:
    """Build the server. Pass router=None for a public demo that only runs the student."""
    app = FastAPI(title="Understudy router", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.demo.allowed_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["content-type"],
    )
    samples = load_samples(config.pipeline.runs_dir / "demo")
    app.state.understudy = AppState(
        config=config,
        job=load_job(config.job),
        student=student,
        router=router,
        limiter=RateLimiter(config.demo.tries_per_minute),
        samples=samples,
        sample_answers=saved_student_answers(samples, student.name),
    )
    app.include_router(routes)
    return app
