from functools import lru_cache

from google import genai

from app.config import get_settings
from app.llm.base import LLMProvider
from app.llm.gemini import GeminiProvider
from app.llm.limited import LimitedLLM
from app.rules.limits import DailyLimit


@lru_cache
def get_llm_provider() -> LLMProvider:
    """Return the LLM provider, created once from the settings and then reused."""
    settings = get_settings()
    client = genai.Client(api_key=settings.gemini_api_key.get_secret_value())
    gemini = GeminiProvider(client, model=settings.gemini_model)
    return LimitedLLM(gemini, DailyLimit(settings.daily_llm_requests))
