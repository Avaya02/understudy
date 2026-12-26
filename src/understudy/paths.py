"""Where every generated file lives. The one place that knows the data/ and runs/ folders."""

from enum import StrEnum
from pathlib import Path

from understudy.config import Config


class Source(StrEnum):
    """Where inputs come from: the generate command, the example agent, or real calls."""

    PIPELINE = "pipeline"
    AGENT = "agent"
    CALLS = "calls"


def invoices_path(config: Config, source: Source = Source.PIPELINE) -> Path:
    """One source's invoices, with their answer keys."""
    if source == Source.CALLS:
        raise ValueError("Real calls have no answer keys. They are in calls_path.")
    if source == Source.AGENT:
        return config.pipeline.data_dir / "agent" / "invoices.jsonl"
    return config.pipeline.data_dir / "invoices.jsonl"


def calls_path(config: Config) -> Path:
    """Every real call: what the router answered, and logs added with understudy import."""
    return config.pipeline.data_dir / "calls.jsonl"


def spans_path(config: Config) -> Path:
    """The agent's OpenTelemetry spans."""
    return config.pipeline.data_dir / "otel" / "spans.jsonl"


def traces_path(config: Config, model_name: str) -> Path:
    """Every answer one model gave. "agent" holds the answers the agent was served."""
    return config.pipeline.data_dir / "traces" / f"{model_name}.jsonl"


def checked_path(config: Config, model_name: str) -> Path:
    """One model's traces with the checker's verdict on each."""
    return config.pipeline.data_dir / "checked" / f"{model_name}.jsonl"


def curated_dir(config: Config) -> Path:
    """The training and validation examples."""
    return config.pipeline.data_dir / "curated"


def evals_dir(config: Config) -> Path:
    """Every eval set, one folder per mined model plus one for frozen exams."""
    return config.pipeline.data_dir / "evals"


def exam_score_path(config: Config, model_name: str) -> Path:
    """One model's score on the held-out layouts: a row of the report card."""
    return config.pipeline.runs_dir / "scores" / f"{model_name}.json"


def agent_score_path(config: Config, model_name: str) -> Path:
    """One model's score on the agent's invoices. Kept out of the report card."""
    return config.pipeline.runs_dir / "scores" / "agent" / f"{model_name}.json"


def eval_set_score_path(config: Config, set_name: str, model_name: str) -> Path:
    """One model's score on one eval set."""
    return config.pipeline.runs_dir / "scores" / "evals" / set_name / f"{model_name}.json"
