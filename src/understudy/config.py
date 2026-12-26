"""Load settings from understudy.toml and secrets from .env."""

import os
import tomllib
from decimal import Decimal
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, ValidationError

# A server can point at another settings file, e.g. one where Ollama runs in a separate container.
DEFAULT_CONFIG_PATH = Path(os.environ.get("UNDERSTUDY_CONFIG", "understudy.toml"))
DEFAULT_ENV_PATH = Path(".env")


class ConfigError(Exception):
    """Raised when settings or secrets are missing or invalid."""


class ModelSettings(BaseModel):
    """One model the kit can call, as described in understudy.toml."""

    # Reject unknown keys, so a typo like "modle_id" fails loudly.
    model_config = ConfigDict(extra="forbid")

    provider: Literal["openai_compat", "gemini", "regex"]
    label: str = ""
    model_id: str
    base_url: str | None = None
    # How long to wait for one answer. A small server with no GPU needs minutes, not seconds.
    timeout_seconds: float = Field(default=120.0, gt=0)
    input_usd_per_million: float = 0.0
    output_usd_per_million: float = 0.0


class PipelineSettings(BaseModel):
    """Paths, the teacher, the held-out layouts and how many calls run at once."""

    model_config = ConfigDict(extra="forbid")

    data_dir: Path = Path("data")
    runs_dir: Path = Path("runs")
    teacher: str = "qwen-9b"
    heldout_layouts: list[str] = Field(default_factory=list)
    workers: int = Field(default=1, ge=1)
    eval_count: int = Field(default=150, ge=1)
    validation_share: float = Field(default=0.1, ge=0, lt=1)
    # An eval set that is the exam instead of the held-out layouts. For jobs with no generator.
    exam_set: str = ""


class TrainingSettings(BaseModel):
    """LoRA training settings for the GPU pod."""

    model_config = ConfigDict(extra="forbid")

    base_model: str = "unsloth/Qwen3.5-2B"
    max_seq_length: int = 4096
    epochs: int = 2
    learning_rate: float = 2e-4
    lora_rank: int = 16
    batch_size: int = 4
    gradient_accumulation: int = 2
    output_dir: Path = Path("runs/student")
    gguf_quantization: str = "q8_0"
    gpu_usd_per_hour: float = 1.99


class GoLiveSettings(BaseModel):
    """The bar the student must clear before the router may give it all traffic."""

    model_config = ConfigDict(extra="forbid")

    min_checker_pass_rate: float = Field(default=0.75, ge=0, le=1)
    min_checker_precision: float = Field(default=0.95, ge=0, le=1)
    # A perfect score on a handful of examples proves nothing.
    min_exam_size: int = Field(default=100, ge=1)


class RouterSettings(BaseModel):
    """Which model the router tries first, which one it falls back to, and the canary share."""

    model_config = ConfigDict(extra="forbid")

    student: str = "student"
    big_model: str = "gemini"
    canary_share: float = Field(default=0.1, ge=0, le=1)
    # The safety switch looks at this many of the student's latest answers.
    safety_window: int = Field(default=20, ge=1)
    # Keep the question and answer of every live call in data/calls.jsonl.
    save_calls: bool = True


class DemoSettings(BaseModel):
    """The public demo API: who may call it, how often, and how many sample invoices it shows."""

    model_config = ConfigDict(extra="forbid")

    # Pydantic copies list defaults per instance, so this is safe to share.
    allowed_origins: list[str] = ["http://localhost:3000"]
    tries_per_minute: int = Field(default=10, ge=1)
    sample_count: int = Field(default=8, ge=1)
    # Models whose saved held-out answers are shown beside the student's live one.
    compare_models: list[str] = ["qwen-2b", "gemini"]
    # Shown on the console when the safety switch has turned the student off.
    alert_note: str = ""


class AgentSettings(BaseModel):
    """The example accounts-payable agent: the model it calls, and when a person must approve."""

    model_config = ConfigDict(extra="forbid")

    # A model name from [models]; "router" sends the agent's calls through understudy serve.
    model: str = "router"
    # Invoices with a grand total above this many rupees always go to a person.
    approval_limit: Decimal = Field(default=Decimal("500000"), gt=0)


class MiningSettings(BaseModel):
    """Failure mining: the embedding model, the model that names clusters, and the cluster cap."""

    model_config = ConfigDict(extra="forbid")

    embedding_model: str = "qwen3-embedding:0.6b"
    embedding_url: str = "http://localhost:11434/v1"
    # A model name from [models]. Empty means the teacher.
    namer: str = ""
    max_clusters: int = Field(default=8, ge=2)


class Config(BaseModel):
    """Everything in understudy.toml."""

    model_config = ConfigDict(extra="forbid")

    # The package that holds the job: its answer shape, prompt, rules and examples.
    job: str = "understudy.jobs.gst_invoice"
    models: dict[str, ModelSettings]
    pipeline: PipelineSettings = Field(default_factory=PipelineSettings)
    training: TrainingSettings = Field(default_factory=TrainingSettings)
    go_live: GoLiveSettings = Field(default_factory=GoLiveSettings)
    router: RouterSettings = Field(default_factory=RouterSettings)
    demo: DemoSettings = Field(default_factory=DemoSettings)
    agent: AgentSettings = Field(default_factory=AgentSettings)
    mining: MiningSettings = Field(default_factory=MiningSettings)

    def get_model(self, name: str) -> ModelSettings:
        """Return the model with this short name, or raise a clear error."""
        if name not in self.models:
            known_names = ", ".join(sorted(self.models))
            raise ConfigError(f"Unknown model '{name}'. Known models: {known_names}")
        return self.models[name]


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> Config:
    """Read understudy.toml and check it against the Config shape."""
    if not path.exists():
        raise ConfigError(f"Config file not found: {path}")
    with path.open("rb") as config_file:
        raw_config = tomllib.load(config_file)
    try:
        return Config.model_validate(raw_config)
    except ValidationError as error:
        raise ConfigError(f"{path} is invalid:\n{error}") from error


def get_secret(name: str, env_path: Path = DEFAULT_ENV_PATH) -> str:
    """Return a secret from the environment or the .env file."""
    # Real environment variables win over .env, so CI and servers can set their own.
    load_dotenv(env_path, override=False)
    value = os.environ.get(name)
    if not value:
        raise ConfigError(f"{name} is not set. Copy .env.example to .env and fill it in.")
    return value
