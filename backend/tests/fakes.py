"""Test helpers shared by several test files."""

from app.schemas.analysis import Emotion, EmotionAnalysis, Energy, Need


def make_analysis(risk_flag: bool = False) -> EmotionAnalysis:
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
