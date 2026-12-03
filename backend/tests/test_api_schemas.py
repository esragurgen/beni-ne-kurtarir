import pytest
from pydantic import TypeAdapter, ValidationError

from app.schemas.analysis import Emotion, EmotionAnalysis, Energy, Need
from app.schemas.api import (
    MAX_TEXT_LENGTH,
    AnalysisResponse,
    AnalyzeRequest,
    AnalyzeResponse,
    SupportResponse,
)

ANALYSIS = EmotionAnalysis(
    primary_emotion=Emotion.SADNESS,
    secondary_emotions=[],
    intensity=5,
    energy=Energy.LOW,
    need=Need.COMFORT,
    summary="Bugün biraz yorgunsun.",
    risk_flag=False,
)


def test_request_strips_whitespace() -> None:
    request = AnalyzeRequest(text="  bugün kötüyüm \n")

    assert request.text == "bugün kötüyüm"


@pytest.mark.parametrize("text", ["", "   ", "\n\t"])
def test_request_rejects_empty_text(text: str) -> None:
    with pytest.raises(ValidationError):
        AnalyzeRequest(text=text)


def test_request_accepts_text_at_max_length() -> None:
    request = AnalyzeRequest(text="a" * MAX_TEXT_LENGTH)

    assert len(request.text) == MAX_TEXT_LENGTH


def test_request_rejects_text_over_max_length() -> None:
    with pytest.raises(ValidationError):
        AnalyzeRequest(text="a" * (MAX_TEXT_LENGTH + 1))


def test_request_error_does_not_contain_text() -> None:
    secret = "private user text " * 200  # too long, so it fails

    with pytest.raises(ValidationError) as exc_info:
        AnalyzeRequest(text=secret)

    assert "private user text" not in str(exc_info.value)


def test_analysis_response_has_type_analysis() -> None:
    data = AnalysisResponse(analysis=ANALYSIS).model_dump(mode="json")

    assert data["type"] == "analysis"
    assert data["analysis"]["primary_emotion"] == "sadness"


def test_support_response_has_only_type() -> None:
    assert SupportResponse().model_dump() == {"type": "support"}


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"type": "support"}, SupportResponse),
        (
            {"type": "analysis", "analysis": ANALYSIS.model_dump()},
            AnalysisResponse,
        ),
    ],
)
def test_response_type_field_selects_the_model(
    data: dict[str, object], expected: type
) -> None:
    response = TypeAdapter(AnalyzeResponse).validate_python(data)

    assert isinstance(response, expected)
