"""Load settings from understudy.toml and secrets from .env."""

import os
import tomllib
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, ValidationError

DEFAULT_CONFIG_PATH = Path("understudy.toml")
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


class TrainingSettings(BaseModel):
    """LoRA training settings for the GPU pod."""

    model_config = ConfigDict(extra="forbid")

    base_model: str = "unsloth/Qwen3.5-2B"
    ollama_base_tag: str = "qwen3.5:2b-q4_K_M"
    max_seq_length: int = 4096
    epochs: int = 2
    learning_rate: float = 2e-4
    lora_rank: int = 16
    batch_size: int = 4
    gradient_accumulation: int = 2
    output_dir: Path = Path("runs/student")
    gguf_quantization: str = "q8_0"
    gpu_usd_per_hour: float = 0.69


class Config(BaseModel):
    """Everything in understudy.toml."""

    model_config = ConfigDict(extra="forbid")

    models: dict[str, ModelSettings]
    pipeline: PipelineSettings = Field(default_factory=PipelineSettings)
    training: TrainingSettings = Field(default_factory=TrainingSettings)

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
