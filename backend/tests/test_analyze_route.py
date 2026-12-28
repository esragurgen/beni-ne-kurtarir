from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api.limits import limit_person
from app.llm.base import LLMBlockedError, LLMError
from app.llm.factory import get_llm_provider
from app.main import app
from app.schemas.analysis import EmotionAnalysis
from app.schemas.api import MAX_TEXT_LENGTH, ErrorResponse
from tests.fakes import FakeLLM, make_analysis

USER_TEXT = "bugün hiçbir şey yolunda gitmedi"


@pytest.fixture(autouse=True)
def clear_overrides() -> Iterator[None]:
    """Remove fake dependencies after each test so they do not leak."""
    yield
    app.dependency_overrides.clear()


def client_with(llm: FakeLLM) -> TestClient:
    """Return a test client whose /analyze uses the fake LLM."""
    app.dependency_overrides[get_llm_provider] = lambda: llm
    app.dependency_overrides[limit_person] = lambda: None
    return TestClient(app)


def test_analysis_is_returned() -> None:
    llm = FakeLLM(make_analysis())

    response = client_with(llm).post("/analyze", json={"text": USER_TEXT})

    assert response.status_code == 200
    body = response.json()
    assert body["type"] == "analysis"
    assert body["analysis"]["summary"] == "Zor bir gün geçirmişsin."


def test_text_is_stripped_before_analysis() -> None:
    llm = FakeLLM(make_analysis())

    client_with(llm).post("/analyze", json={"text": f"  {USER_TEXT} \n"})

    assert llm.received == [USER_TEXT]


@pytest.mark.parametrize(
    "result",
    [make_analysis(risk_flag=True), LLMBlockedError("blocked")],
    ids=["risk_flag", "blocked"],
)
def test_crisis_returns_only_support(result: EmotionAnalysis | Exception) -> None:
    llm = FakeLLM(result)

    response = client_with(llm).post("/analyze", json={"text": USER_TEXT})

    assert response.status_code == 200
    assert response.json() == {"type": "support"}


def test_llm_error_returns_503_without_user_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    llm = FakeLLM(LLMError("Could not reach Gemini"))

    response = client_with(llm).post("/analyze", json={"text": USER_TEXT})

    assert response.status_code == 503
    assert response.json() == {"detail": "analysis_unavailable"}
    assert "Could not reach Gemini" in caplog.text  # the failure is logged
    assert USER_TEXT not in caplog.text  # but never the user's text


def test_503_body_matches_documented_model() -> None:
    llm = FakeLLM(LLMError("Could not reach Gemini"))

    response = client_with(llm).post("/analyze", json={"text": USER_TEXT})

    # Fails if the route and the documented model drift apart.
    ErrorResponse.model_validate(response.json())


def test_503_is_documented_in_openapi() -> None:
    schema = TestClient(app).get("/openapi.json").json()

    responses = schema["paths"]["/analyze"]["post"]["responses"]
    assert "503" in responses
    content = responses["503"]["content"]["application/json"]
    assert content["schema"]["$ref"].endswith("/ErrorResponse")


@pytest.mark.parametrize(
    "text", ["", "   ", "a" * (MAX_TEXT_LENGTH + 1)], ids=["empty", "spaces", "long"]
)
def test_invalid_text_is_rejected_before_analysis(text: str) -> None:
    llm = FakeLLM(make_analysis())

    response = client_with(llm).post("/analyze", json={"text": text})

    assert response.status_code == 422
    assert llm.received == []
