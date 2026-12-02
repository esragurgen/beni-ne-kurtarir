from typing import Protocol

from app.schemas.analysis import EmotionAnalysis


class LLMError(Exception):
    """Raised when the LLM cannot return a valid analysis.

    The message must never contain the user's text.
    """


class LLMProvider(Protocol):
    """Interface that every LLM provider implements."""

    async def analyze(self, text: str) -> EmotionAnalysis:
        """Analyze the user's text and return a validated result."""
        ...
