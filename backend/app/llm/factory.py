from functools import lru_cache

from google import genai

from app.config import get_settings
from app.llm.base import LLMProvider
from app.llm.gemini import GeminiProvider


@lru_cache
def get_llm_provider() -> LLMProvider:
    """Return the LLM provider, created once from the settings and then reused."""
    settings = get_settings()
    client = genai.Client(api_key=settings.gemini_api_key.get_secret_value())
    return GeminiProvider(client, model=settings.gemini_model)
