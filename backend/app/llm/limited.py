from collections.abc import Sequence

from app.llm.base import LLMLimitError, LLMProvider
from app.rules.limits import DailyLimit
from app.schemas.analysis import EmotionAnalysis
from app.schemas.answers import UserAnswers
from app.schemas.candidate import Candidate
from app.schemas.recommendation import (
    LyricsVerdicts,
    Selection,
    SongSuggestions,
    Translations,
)


class LimitedLLM:
    """An LLMProvider that stops asking the real one after the daily limit."""

    def __init__(self, llm: LLMProvider, limit: DailyLimit) -> None:
        self._llm = llm
        self._limit = limit

    async def analyze(self, text: str) -> EmotionAnalysis:
        self._take()
        return await self._llm.analyze(text)

    async def select(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        candidates: Sequence[Candidate],
    ) -> Selection:
        self._take()
        return await self._llm.select(analysis, answers, candidates)

    async def translate(self, texts: Sequence[str]) -> Translations:
        self._take()
        return await self._llm.translate(texts)

    async def suggest_songs(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        seen: Sequence[str],
    ) -> SongSuggestions:
        self._take()
        return await self._llm.suggest_songs(analysis, answers, seen)

    async def check_lyrics(self, lyrics: Sequence[str]) -> LyricsVerdicts:
        self._take()
        return await self._llm.check_lyrics(lyrics)

    def _take(self) -> None:
        if not self._limit.take():
            raise LLMLimitError("The daily LLM limit is reached")
