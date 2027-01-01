from collections.abc import Sequence
from typing import Protocol

from app.schemas.analysis import EmotionAnalysis
from app.schemas.answers import UserAnswers
from app.schemas.candidate import Candidate
from app.schemas.recommendation import (
    LyricsVerdicts,
    Selection,
    SongSuggestions,
    Translations,
)


class LLMError(Exception):
    """Raised when the LLM cannot return a valid answer.

    The message must never contain the user's text.
    """


class LLMProvider(Protocol):
    """Interface that every LLM provider implements."""

    async def analyze(self, text: str) -> EmotionAnalysis:
        """Analyze the user's text and return a validated result."""
        ...

    async def select(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        candidates: Sequence[Candidate],
    ) -> Selection:
        """Choose the best candidates for the user.

        Candidates are numbered from 1. The numbers in the result are not
        checked against the list; the caller must do it.
        """
        ...

    async def translate(self, texts: Sequence[str]) -> Translations:
        """Translate the texts to Turkish.

        Texts are numbered from 1. As in select, the numbers are not checked.
        """
        ...

    async def suggest_songs(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        seen: Sequence[str],
    ) -> SongSuggestions:
        """Suggest songs from memory; the caller must check that they exist and fit.

        Seen songs, written as "artist - title", were shown before or did not fit.
        """
        ...

    async def check_lyrics(self, lyrics: Sequence[str]) -> LyricsVerdicts:
        """Say for every song what its lyrics are like.

        Songs are numbered from 1. As in select, the numbers are not checked.
        """
        ...


class LLMLimitError(LLMError):
    """Raised when the app's own daily LLM limit is reached."""


class LLMBlockedError(LLMError):
    """Raised when the provider refuses to answer, for example for safety reasons."""
