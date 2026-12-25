"""The HTTP server: the router's chat endpoint from chat.py, plus the demo page's API."""

import logging

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from understudy.config import Config
from understudy.console.build import load_console
from understudy.console.schemas import ConsoleData
from understudy.jobs.base import load_job
from understudy.models.base import AsyncModelClient
from understudy.report import load_latest_report
from understudy.router import chat
from understudy.router.demo import RateLimiter, load_samples, make_answer
from understudy.router.modes import Router, try_call
from understudy.router.passthrough import Passthrough
from understudy.router.replay import load_latest_stats
from understudy.router.schemas import (
    DemoReport,
    ModelAnswer,
    RouterStats,
    Sample,
    SampleSummary,
    TryRequest,
    TryResult,
)
from understudy.router.state import AppState, get_state

routes = APIRouter()
logger = logging.getLogger(__name__)


@routes.get("/health")
async def health(request: Request) -> dict[str, str]:
    """Liveness check for Docker and the deploy platform."""
    router = get_state(request).router
    if router is None:
        return {"status": "ok", "mode": "demo-only"}
    student = "paused by the safety switch" if router.student_paused else "ok"
    return {"status": "ok", "mode": router.mode.value, "student": student}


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


def create_app(
    config: Config,
    student: AsyncModelClient,
    router: Router | None,
    passthrough: Passthrough | None = None,
) -> FastAPI:
    """Build the server. Without a router and passthrough, only the demo's student runs."""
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
        passthrough=passthrough,
        limiter=RateLimiter(config.demo.tries_per_minute),
        samples=samples,
        sample_answers=saved_student_answers(samples, student.name),
    )
    app.include_router(routes)
    app.include_router(chat.routes)
    return app
