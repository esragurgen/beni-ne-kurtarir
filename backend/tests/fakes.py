"""Test helpers shared by several test files."""

from typing import Any

from app.schemas.analysis import EmotionAnalysis

# A valid analysis as the LLM would send it (JSON-like data).
ANALYSIS_DATA: dict[str, Any] = {
    "primary_emotion": "sadness",
    "secondary_emotions": ["loneliness", "fatigue"],
    "intensity": 7,
    "energy": "low",
    "need": "comfort",
    "summary": "Zor bir gün geçirmişsin.",
    "risk_flag": False,
    "film": {
        "genres": ["comedy", "drama"],
        "titles": [
            {"title": "Paddington 2", "year": 2017, "kind": "movie"},
            {"title": "Ted Lasso", "year": 2020, "kind": "tv"},
            {"title": "Amélie", "year": 2001, "kind": "movie"},
        ],
    },
}


def make_analysis(risk_flag: bool = False) -> EmotionAnalysis:
    return EmotionAnalysis.model_validate(ANALYSIS_DATA | {"risk_flag": risk_flag})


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
