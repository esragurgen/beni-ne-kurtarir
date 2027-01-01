from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.api.limits import get_person_limit, visitor_key
from app.api.recommend import get_content_providers
from app.config import Settings, get_settings
from app.llm.base import LLMLimitError
from app.llm.factory import get_llm_provider
from app.llm.limited import LimitedLLM
from app.main import app
from app.rules.limits import DailyLimit
from app.schemas.api import LimitResponse
from app.schemas.recommendation import Category
from tests.fakes import (
    ANALYSIS_DATA,
    FakeContentProvider,
    FakeLLM,
    make_film,
    make_selection,
)

TEXT = {"text": "yorgunum"}
RECOMMEND = {
    "analysis": ANALYSIS_DATA,
    "answers": {"direction": "stay", "time": "evening"},
}


@pytest.fixture(autouse=True)
def clear_overrides() -> Iterator[None]:
    yield
    app.dependency_overrides.clear()


def make_settings(**changes: Any) -> Settings:
    return Settings(
        _env_file=None,  # never read the developer's real .env file
        gemini_api_key="fake-gemini-key",
        gemini_model="fake-model",
        tmdb_read_access_token="fake-tmdb-token",
        hardcover_api_token="fake-hardcover-token",
        google_books_api_key="fake-google-key",
        **changes,
    )


def make_client(
    person: int = 100, llm_requests: int = 100
) -> tuple[TestClient, FakeLLM]:
    settings = make_settings()
    fake = FakeLLM(selection=make_selection(2))
    limit = DailyLimit(person)
    llm = LimitedLLM(fake, DailyLimit(llm_requests))
    providers = {Category.FILM: FakeContentProvider([make_film(1), make_film(2)])}
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_person_limit] = lambda: limit
    app.dependency_overrides[get_llm_provider] = lambda: llm
    app.dependency_overrides[get_content_providers] = lambda: providers
    return TestClient(app, client=("203.0.113.1", 1234)), fake


def test_limit_counts_each_key_apart() -> None:
    limit = DailyLimit(2)

    assert [limit.take("a") for _ in range(3)] == [True, True, False]
    assert limit.take("b")


def test_limit_starts_again_and_forgets_visitors_the_next_day() -> None:
    day = date(2026, 1, 1)
    limit = DailyLimit(1, today=lambda: day)
    limit.take("a")
    assert not limit.take("a")

    day = date(2026, 1, 2)

    assert limit.take("b")
    assert set(limit._used) == {"b"}
    assert limit.take("a")


def test_person_limit_covers_both_endpoints_and_stops_before_the_llm() -> None:
    client, llm = make_client(person=2)
    assert client.post("/analyze", json=TEXT).status_code == 200
    assert client.post("/recommend", json=RECOMMEND).is_success
    for path, body in (("/analyze", TEXT), ("/recommend", RECOMMEND)):
        response = client.post(path, json=body)
        assert response.status_code == 429
        LimitResponse.model_validate(response.json())
    assert len(llm.received) == 1

    fake = {"X-Forwarded-For": "9.9.9.9"}
    assert client.post("/analyze", json=TEXT, headers=fake).status_code == 429
    other = TestClient(app, client=("203.0.113.2", 1234))
    assert other.post("/analyze", json=TEXT).status_code == 200


def test_site_limit_stops_analysis_for_everyone() -> None:
    client, llm = make_client(llm_requests=1)

    assert client.post("/analyze", json=TEXT).status_code == 200
    response = client.post("/analyze", json=TEXT)

    assert response.status_code == 429
    assert response.json() == {"detail": "daily_limit"}
    assert len(llm.received) == 1


def test_recommendations_still_come_without_the_llm_after_the_site_limit() -> None:
    client, llm = make_client(llm_requests=1)
    client.post("/analyze", json=TEXT)

    response = client.post("/recommend", json=RECOMMEND)

    films = response.json()["recommendations"]["film"]
    assert [film["title"] for film in films] == ["Film 1", "Film 2"]  # no LLM choice
    assert llm.offered == []


@pytest.mark.anyio
async def test_translation_counts_too() -> None:
    llm = LimitedLLM(FakeLLM(), DailyLimit(1))
    await llm.analyze("yorgunum")

    with pytest.raises(LLMLimitError):
        await llm.translate(["A coach."])


VISITOR = "203.0.113.1"
# What the backend saw on Render: directly, and through the static site.
DIRECT = f"{VISITOR}, 172.69.182.208, 10.29.232.156"
STATIC_SITE = (
    f"{VISITOR}, 104.23.180.166, 104.23.180.166,74.220.48.245, "
    "172.68.194.195, 10.24.218.222"
)


@pytest.mark.parametrize(
    ("peer", "forwarded", "expected"),
    [
        (VISITOR, None, VISITOR),
        (VISITOR, "9.9.9.9", VISITOR),  # not from a proxy, so the header is ignored
        ("10.29.232.156", DIRECT, VISITOR),
        ("10.24.218.222", STATIC_SITE, VISITOR),
        ("10.24.218.222", f"9.9.9.9,{STATIC_SITE}", VISITOR),  # made-up first one
        ("10.29.232.156", f"9.9.9.9, 10.0.0.1,{DIRECT}", VISITOR),
        ("10.0.0.1", "nonsense", "10.0.0.1"),
        ("10.0.0.1", None, "10.0.0.1"),
        ("10.0.0.1", "2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("10.0.0.1", "2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),
        ("testclient", None, "testclient"),
    ],
)
def test_visitor_key(peer: str, forwarded: str | None, expected: str) -> None:
    networks = "10.0.0.0/8, 74.220.48.0/20 104.16.0.0/13 172.64.0.0/13"
    settings = make_settings(trusted_proxy_networks=networks)
    headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded else []
    request = Request({"type": "http", "client": (peer, 1234), "headers": headers})

    assert visitor_key(request, settings.trusted_proxy_networks) == expected


def test_networks_are_read_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TRUSTED_PROXY_NETWORKS", "10.0.0.0/8 2606:4700::/32")

    networks = make_settings().trusted_proxy_networks

    assert [str(network) for network in networks] == ["10.0.0.0/8", "2606:4700::/32"]
