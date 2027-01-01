from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app import main
from app.api.limits import limit_person
from app.api.recommend import get_content_providers
from app.config import Settings
from app.llm.factory import get_llm_provider
from app.main import app
from app.providers.film import FilmProvider
from app.schemas.api import MAX_SEEN
from app.schemas.candidate import MAX_KEY_LENGTH
from app.schemas.recommendation import Category
from tests.fakes import (
    ANALYSIS_DATA,
    FakeContentProvider,
    FakeLLM,
    make_film,
    make_selection,
)

BODY: dict[str, Any] = {
    "analysis": ANALYSIS_DATA,
    "answers": {"direction": "stay", "time": "evening"},
}


@pytest.fixture(autouse=True)
def clear_overrides() -> Iterator[None]:
    """Remove fake dependencies after each test so they do not leak."""
    yield
    app.dependency_overrides.clear()


def make_client() -> TestClient:
    llm = FakeLLM(selection=make_selection(2))
    providers = {Category.FILM: FakeContentProvider([make_film(1), make_film(2)])}
    app.dependency_overrides[get_llm_provider] = lambda: llm
    app.dependency_overrides[limit_person] = lambda: None
    app.dependency_overrides[get_content_providers] = lambda: providers
    return TestClient(app)


def test_recommendations_are_returned() -> None:
    response = make_client().post("/recommend", json=BODY)

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "recommendations"
    film, other = body["recommendations"]["film"]  # the choice first
    assert other["title"] == "Film 1"
    assert film["title"] == "Film 2"
    assert film["url"] == "https://www.themoviedb.org/movie/2"


def test_risk_flag_returns_only_support() -> None:
    body = BODY | {"analysis": ANALYSIS_DATA | {"risk_flag": True}}

    response = make_client().post("/recommend", json=body)

    assert response.json() == {"type": "support"}


@pytest.mark.parametrize(
    "change",
    [
        {"analysis": {}},
        {"answers": {"direction": "stay", "time": "forever"}},
    ],
    ids=["bad_analysis", "bad_answers"],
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
        hardcover_api_token="fake-hardcover-token",
        google_books_api_key="fake-google-key",
    )
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    monkeypatch.setattr(main, "get_llm_provider", FakeLLM)

    with TestClient(app):  # "with" runs startup and shutdown
        provider = app.state.content_providers[Category.FILM]
        assert isinstance(provider, FilmProvider)
        assert not provider._tmdb._http.is_closed

    assert provider._tmdb._http.is_closed


def test_seen_titles_are_not_returned_again() -> None:
    body = BODY | {"seen": {"film": ["movie-1"]}}

    response = make_client().post("/recommend", json=body)

    titles = [f["title"] for f in response.json()["recommendations"]["film"]]
    assert titles == ["Film 2"]


@pytest.mark.parametrize(
    "seen",
    [
        {"film": ["x"] * (MAX_SEEN + 1)},
        {"film": ["x" * (MAX_KEY_LENGTH + 1)]},
        {"game": []},
    ],
)
def test_invalid_seen_list_is_rejected(seen: dict[str, list[str]]) -> None:
    response = make_client().post("/recommend", json=BODY | {"seen": seen})

    assert response.status_code == 422
