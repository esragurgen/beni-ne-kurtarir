from collections.abc import Sequence
from typing import Protocol

from app.schemas.analysis import EmotionAnalysis
from app.schemas.answers import UserAnswers
from app.schemas.candidate import AnyCandidate


class ContentProvider(Protocol):
    """Interface that every content category (film, music, ...) implements."""

    # True if the LLM may see the candidates, choose between them and explain why.
    # False: the first candidates are shown without a reason.
    llm_selects: bool

    async def search_candidates(
        self, analysis: EmotionAnalysis, answers: UserAnswers
    ) -> Sequence[AnyCandidate]:
        """Return real content that fits the analysis and the user's answers.

        Must not raise when the external API fails; return an empty list instead.
        """
        ...
