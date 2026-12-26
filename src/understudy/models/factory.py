"""Build the right client for a model's short name in understudy.toml."""

from understudy.config import Config, ConfigError, get_secret
from understudy.jobs.base import load_job
from understudy.models.base import AsyncModelClient, ModelClient
from understudy.models.gemini import GeminiClient
from understudy.models.openai_compat import OpenAICompatClient
from understudy.models.rules import RulesClient


def api_key_for(name: str, config: Config) -> str:
    """The API key a model needs, or an empty string for a local model."""
    if config.get_model(name).provider == "gemini":
        return get_secret("GEMINI_API_KEY")
    return ""


def build_client(name: str, config: Config) -> ModelClient:
    """Return a ready client for the named model."""
    settings = config.get_model(name)
    if settings.provider == "gemini":
        return GeminiClient(name, settings, api_key_for(name, config))
    if settings.provider == "regex":
        job = load_job(config.job)
        if job.baseline is None:
            raise ConfigError(f"'{name}' needs rules, but {config.job} has no baseline.")
        return RulesClient(name, job)
    return OpenAICompatClient(name, settings)


def build_async_client(name: str, config: Config) -> AsyncModelClient:
    """Return a client the router can await. The regex baseline is not a model, so it is refused."""
    settings = config.get_model(name)
    if settings.provider == "regex":
        raise ConfigError(f"'{name}' is the regex baseline and cannot sit behind the router.")
    if settings.provider == "gemini":
        return GeminiClient(name, settings, api_key_for(name, config))
    return OpenAICompatClient(name, settings)
