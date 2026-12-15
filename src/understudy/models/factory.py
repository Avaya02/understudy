"""Build the right client for a model's short name in understudy.toml."""

from understudy.config import Config, ConfigError, get_secret
from understudy.models.base import AsyncModelClient, ModelClient
from understudy.models.gemini import GeminiClient
from understudy.models.openai_compat import OpenAICompatClient
from understudy.regex_baseline import RegexClient


def build_client(name: str, config: Config) -> ModelClient:
    """Return a ready client for the named model."""
    settings = config.get_model(name)
    if settings.provider == "gemini":
        return GeminiClient(name, settings, get_secret("GEMINI_API_KEY"))
    if settings.provider == "regex":
        return RegexClient(name)
    return OpenAICompatClient(name, settings)


def build_async_client(name: str, config: Config) -> AsyncModelClient:
    """Return a client the router can await. The regex baseline is not a model, so it is refused."""
    settings = config.get_model(name)
    if settings.provider == "regex":
        raise ConfigError(f"'{name}' is the regex baseline and cannot sit behind the router.")
    if settings.provider == "gemini":
        return GeminiClient(name, settings, get_secret("GEMINI_API_KEY"))
    return OpenAICompatClient(name, settings)
