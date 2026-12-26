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
    Recommendation,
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
) -> list[Recommendation]:
    """Recommend content in one category; empty if there are no candidates."""
    candidates = await provider.search_candidates(analysis, answers)
    if not candidates:
        return []
    if not provider.llm_selects:
        return _without_reasons(candidates)

    try:
        selection = await llm.select(text, analysis, answers, candidates)
    except LLMBlockedError:
        raise
    except LLMError as error:
        # LLMError messages never contain the user's text, so this is safe to log.
        logger.warning("Selection failed, using the first candidates: %s", error)
        return _without_reasons(candidates)

    chosen = _chosen(selection, candidates)
    if not chosen:
        logger.warning("Selection has no known candidate, using the first ones")
        return _without_reasons(candidates)
    return chosen


def _chosen(
    selection: Selection, candidates: Sequence[AnyCandidate]
) -> list[Recommendation]:
    """Match the picks to our candidates; unknown and repeated numbers are dropped."""
    reasons: dict[int, str] = {}
    for pick in selection.picks:
        if 1 <= pick.number <= len(candidates):
            reasons.setdefault(pick.number, pick.reason)
    return [
        Recommendation(item=candidates[number - 1], reason=reason)
        for number, reason in reasons.items()
    ]


def _without_reasons(candidates: Sequence[AnyCandidate]) -> list[Recommendation]:
    """The first candidates: they follow the rules and the best ones come first."""
    return [Recommendation(item=c, reason=None) for c in candidates[:MAX_PICKS]]
