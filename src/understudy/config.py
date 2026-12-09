"""Load settings from understudy.toml and secrets from .env."""

import os
import tomllib
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, ValidationError

DEFAULT_CONFIG_PATH = Path("understudy.toml")
DEFAULT_ENV_PATH = Path(".env")


class ConfigError(Exception):
    """Raised when settings or secrets are missing or invalid."""


class ModelSettings(BaseModel):
    """One model the kit can call, as described in understudy.toml."""

    # Reject unknown keys, so a typo like "modle_id" fails loudly.
    model_config = ConfigDict(extra="forbid")

    provider: Literal["openai_compat", "gemini"]
    model_id: str
    base_url: str | None = None
    input_usd_per_million: float = 0.0
    output_usd_per_million: float = 0.0


class Config(BaseModel):
    """Everything in understudy.toml."""

    model_config = ConfigDict(extra="forbid")

    models: dict[str, ModelSettings]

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
