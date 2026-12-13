"""Build the right client for a model's short name in understudy.toml."""

from understudy.config import Config, get_secret
from understudy.models.base import ModelClient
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
