from collections.abc import Sequence
from typing import Protocol

from app.schemas.analysis import EmotionAnalysis
from app.schemas.answers import UserAnswers
from app.schemas.candidate import AnyCandidate


class ContentProvider(Protocol):
    """Interface that every content category (film, music, ...) implements."""

    async def search_candidates(
        self, analysis: EmotionAnalysis, answers: UserAnswers
    ) -> Sequence[AnyCandidate]:
        """Return real content that fits the analysis and the user's answers.

        Must not raise when the external API fails; return an empty list instead.
        """
        ...
