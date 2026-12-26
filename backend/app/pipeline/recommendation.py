import asyncio
import logging
from collections.abc import Mapping, Sequence

from app.llm.base import LLMBlockedError, LLMError, LLMProvider
from app.providers.base import ContentProvider
from app.schemas.analysis import EmotionAnalysis
from app.schemas.answers import UserAnswers
from app.schemas.api import (
    RecommendationsResponse,
    RecommendResponse,
    SupportResponse,
)
from app.schemas.candidate import AnyCandidate
from app.schemas.recommendation import (
    MAX_PICKS,
    Category,
    Selection,
)

logger = logging.getLogger(__name__)


async def run_recommendation(
    text: str,
    analysis: EmotionAnalysis,
    answers: UserAnswers,
    llm: LLMProvider,
    providers: Mapping[Category, ContentProvider],
) -> RecommendResponse:
    """Recommend content in every category, or return a support answer.

    The analysis comes back from the client, so risk_flag is checked again here.
    """
    if analysis.risk_flag:
        return SupportResponse()

    try:
        results = await asyncio.gather(
            *(_recommend(text, analysis, answers, llm, p) for p in providers.values())
        )
    except LLMBlockedError:
        # Same careful choice as in the analysis step.
        return SupportResponse()

    return RecommendationsResponse(
        recommendations=dict(zip(providers, results, strict=True))
    )


async def _recommend(
    text: str,
    analysis: EmotionAnalysis,
    answers: UserAnswers,
    llm: LLMProvider,
    provider: ContentProvider,
) -> list[AnyCandidate]:
    """Recommend content in one category; empty if there are no candidates."""
    candidates = await provider.search_candidates(analysis, answers)
    if not candidates:
        return []
    if not provider.llm_selects:
        return _first(candidates)

    try:
        selection = await llm.select(text, analysis, answers, candidates)
    except LLMBlockedError:
        raise
    except LLMError as error:
        # LLMError messages never contain the user's text, so this is safe to log.
        logger.warning("Selection failed, using the first candidates: %s", error)
        return _first(candidates)

    chosen = _chosen(selection, candidates)
    if not chosen:
        logger.warning("Selection has no known candidate, using the first ones")
        return _first(candidates)
    return chosen


def _chosen(
    selection: Selection, candidates: Sequence[AnyCandidate]
) -> list[AnyCandidate]:
    """Match the picks to our candidates; unknown and repeated numbers are dropped."""
    return [
        candidates[number - 1]
        for number in dict.fromkeys(selection.picks)
        if 1 <= number <= len(candidates)
    ]


def _first(candidates: Sequence[AnyCandidate]) -> list[AnyCandidate]:
    """The first candidates: they follow the rules and the best ones come first."""
    return list(candidates[:MAX_PICKS])
