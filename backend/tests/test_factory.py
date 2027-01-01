from collections.abc import Iterator

import pytest

from app.config import Settings
from app.llm import factory
from app.llm.factory import get_llm_provider
from app.llm.gemini import GeminiProvider
from app.llm.limited import LimitedLLM


@pytest.fixture(autouse=True)
def fake_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Use fake settings and start every test with an empty cache."""
    settings = Settings(
        _env_file=None,  # never read the developer's real .env file
        gemini_api_key="fake-gemini-key",
        gemini_model="fake-model",
        tmdb_read_access_token="fake-tmdb-token",
        hardcover_api_token="fake-hardcover-token",
        google_books_api_key="fake-google-key",
    )
    monkeypatch.setattr(factory, "get_settings", lambda: settings)
    get_llm_provider.cache_clear()
    yield
    get_llm_provider.cache_clear()


def test_provider_is_gemini_with_model_from_settings() -> None:
    provider = get_llm_provider()

    assert isinstance(provider, LimitedLLM)
    assert isinstance(provider._llm, GeminiProvider)
    assert provider._llm._model == "fake-model"


def test_provider_is_created_once() -> None:
    assert get_llm_provider() is get_llm_provider()
