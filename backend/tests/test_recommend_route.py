from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import main
from app.api.recommend import get_content_providers
from app.config import Settings
from app.llm.factory import get_llm_provider
from app.main import app
from app.providers.film import FilmProvider
from app.schemas.recommendation import Category, Pick, Selection
from tests.fakes import ANALYSIS_DATA, FakeContentProvider, FakeLLM, make_film

BODY: dict[str, Any] = {
    "text": "bugün hiçbir şey yolunda gitmedi",
    "analysis": ANALYSIS_DATA,
    "answers": {"direction": "stay", "time": "evening"},
}


@pytest.fixture(autouse=True)
def clear_overrides() -> Iterator[None]:
    """Remove fake dependencies after each test so they do not leak."""
    yield
    app.dependency_overrides.clear()


def make_client() -> TestClient:
    llm = FakeLLM(selection=Selection(picks=[Pick(number=2, reason="Sana iyi gelir.")]))
    providers = {Category.FILM: FakeContentProvider([make_film(1), make_film(2)])}
    app.dependency_overrides[get_llm_provider] = lambda: llm
    app.dependency_overrides[get_content_providers] = lambda: providers
    return TestClient(app)


def test_recommendations_are_returned() -> None:
    response = make_client().post("/recommend", json=BODY)

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "recommendations"
    [film] = body["recommendations"]["film"]
    assert film["reason"] == "Sana iyi gelir."
    assert film["item"]["title"] == "Film 2"
    assert film["item"]["url"] == "https://www.themoviedb.org/movie/2"


def test_risk_flag_returns_only_support() -> None:
    body = BODY | {"analysis": ANALYSIS_DATA | {"risk_flag": True}}

    response = make_client().post("/recommend", json=body)

    assert response.json() == {"type": "support"}


@pytest.mark.parametrize(
    "change",
    [
        {"text": "  "},
        {"analysis": {}},
        {"answers": {"direction": "stay", "time": "forever"}},
    ],
    ids=["empty_text", "bad_analysis", "bad_answers"],
)
def test_invalid_body_is_rejected(change: dict[str, Any]) -> None:
    assert make_client().post("/recommend", json=BODY | change).status_code == 422


def test_startup_opens_providers_and_shutdown_closes_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        _env_file=None,  # never read the developer's real .env file
        gemini_api_key="fake-gemini-key",
        gemini_model="fake-model",
        tmdb_read_access_token="fake-tmdb-token",
        lastfm_api_key="fake-lastfm-key",
    )
    monkeypatch.setattr(main, "get_settings", lambda: settings)

    with TestClient(app):  # "with" runs startup and shutdown
        provider = app.state.content_providers[Category.FILM]
        assert isinstance(provider, FilmProvider)
        assert not provider._tmdb._http.is_closed

    assert provider._tmdb._http.is_closed
