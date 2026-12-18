from collections.abc import Sequence
from typing import Protocol

from app.schemas.analysis import EmotionAnalysis
from app.schemas.candidate import Candidate


class ContentProvider(Protocol):
    """Interface that every content category (film, music, ...) implements."""

    async def search_candidates(self, analysis: EmotionAnalysis) -> Sequence[Candidate]:
        """Return real content that fits the analysis.

        Must not raise when the external API fails; return an empty list instead.
        """
        ...
