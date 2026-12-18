from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from app.settings import Settings


def build_chat_model(settings: Settings) -> BaseChatModel:
    """The chat model behind every agent: OpenRouter through its OpenAI-compatible API. The model is one setting,
    and OpenRouter falls back to `OPENROUTER_FALLBACK_MODELS` in order when the first one is busy or down."""
    extra_body: dict[str, Any] = {}
    if settings.fallback_models:
        extra_body["models"] = [settings.openrouter_model, *settings.fallback_models]
    return ChatOpenAI(
        model=settings.openrouter_model,
        base_url=settings.openrouter_base_url,
        api_key=SecretStr(settings.openrouter_api_key or "unset"),
        timeout=settings.openrouter_timeout_seconds,
        temperature=0.3,
        max_retries=1,
        streaming=True,
        extra_body=extra_body or None,
        default_headers=_attribution_headers(settings),
    )


def _attribution_headers(settings: Settings) -> dict[str, str]:
    """OpenRouter's optional app attribution: the app's name, and its site when one is set."""
    headers = {"X-Title": settings.openrouter_app_name}
    if settings.openrouter_site_url:
        headers["HTTP-Referer"] = settings.openrouter_site_url
    return headers
