from collections.abc import Collection, Sequence
from typing import Protocol

from app.schemas.analysis import EmotionAnalysis
from app.schemas.answers import UserAnswers
from app.schemas.candidate import AnyCandidate


class ContentProvider(Protocol):
    """Interface that every content category (film, music, ...) implements."""

    # True if the LLM may see the candidates, and choose between them.
    # False: the first candidates are shown.
    llm_selects: bool

    async def search_candidates(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        seen: Collection[str] = (),
    ) -> Sequence[AnyCandidate]:
        """Return real content that fits the analysis and the user's answers.

        Candidates whose key is in seen were shown before and are left out.

        Must not raise when the external API fails; return an empty list instead.
        """
        ...

    async def complete(self, chosen: Sequence[AnyCandidate]) -> Sequence[AnyCandidate]:
        """Add what is only needed for the few titles that are shown.

        Must not raise either; return the titles as they are instead.
        """
        ...
