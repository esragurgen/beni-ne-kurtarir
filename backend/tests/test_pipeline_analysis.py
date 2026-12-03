import pytest

from app.llm.base import LLMBlockedError, LLMError
from app.pipeline.analysis import run_analysis
from app.schemas.analysis import Emotion, EmotionAnalysis, Energy, Need
from app.schemas.api import AnalysisResponse, SupportResponse

pytestmark = pytest.mark.anyio

USER_TEXT = "bugün hiçbir şey yolunda gitmedi"


def make_analysis(risk_flag: bool) -> EmotionAnalysis:
    return EmotionAnalysis(
        primary_emotion=Emotion.SADNESS,
        secondary_emotions=[],
        intensity=7,
        energy=Energy.LOW,
        need=Need.COMFORT,
        summary="Zor bir gün geçirmişsin.",
        risk_flag=risk_flag,
    )


class FakeLLM:
    """A small LLMProvider for tests: returns the result, or raises it."""

    def __init__(self, result: EmotionAnalysis | Exception) -> None:
        self.result = result
        self.received: list[str] = []

    async def analyze(self, text: str) -> EmotionAnalysis:
        self.received.append(text)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


async def test_normal_analysis_is_returned() -> None:
    analysis = make_analysis(risk_flag=False)
    llm = FakeLLM(analysis)

    response = await run_analysis(USER_TEXT, llm)

    assert isinstance(response, AnalysisResponse)
    assert response.analysis == analysis
    assert llm.received == [USER_TEXT]


async def test_risk_flag_returns_support() -> None:
    llm = FakeLLM(make_analysis(risk_flag=True))

    response = await run_analysis(USER_TEXT, llm)

    assert isinstance(response, SupportResponse)


async def test_blocked_text_returns_support() -> None:
    llm = FakeLLM(LLMBlockedError("blocked"))

    response = await run_analysis(USER_TEXT, llm)

    assert isinstance(response, SupportResponse)


async def test_other_llm_errors_are_passed_on() -> None:
    llm = FakeLLM(LLMError("no valid analysis"))

    with pytest.raises(LLMError):
        await run_analysis(USER_TEXT, llm)
