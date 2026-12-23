"""Answers with a job's plain rules, through the same interface as a model."""

from understudy.jobs.base import Job
from understudy.models.base import ModelResponse


class RulesClient:
    """Wraps a job's baseline, so eval treats it like any other model."""

    def __init__(self, name: str, job: Job) -> None:
        self.name = name
        self.job = job

    def complete(self, system_prompt: str, user_prompt: str) -> ModelResponse:
        """Ignore the system prompt and run the rules on the input text."""
        answer = self.job.baseline(self.job.input_text(user_prompt))
        return ModelResponse(
            text=answer.model_dump_json(),
            input_tokens=0,
            output_tokens=0,
            latency_ms=0,
            cost_usd=0.0,
        )
