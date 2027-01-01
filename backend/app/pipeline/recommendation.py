import asyncio
import logging
from collections.abc import Collection, Mapping, Sequence

from app.llm.base import LLMError, LLMProvider
from app.pipeline.lyrics import keep_fitting_songs
from app.pipeline.translation import translate_overviews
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

# A longer reason means that the LLM ignored the instructions; it is not shown.
MAX_REASON_LENGTH = 200


async def run_recommendation(
    analysis: EmotionAnalysis,
    answers: UserAnswers,
    llm: LLMProvider,
    providers: Mapping[Category, ContentProvider],
    seen: Mapping[Category, Collection[str]] | None = None,
) -> RecommendResponse:
    """Recommend content in the categories the user wants, or return a support answer.

    The analysis comes back from the client, so risk_flag is checked again here.
    """
    if analysis.risk_flag:
        return SupportResponse()

    seen = seen or {}
    if answers.categories:
        providers = {c: p for c, p in providers.items() if c in answers.categories}
    results = await asyncio.gather(
        *(
            _recommend(analysis, answers, llm, provider, seen.get(category, ()))
            for category, provider in providers.items()
        )
    )
    return RecommendationsResponse(
        recommendations=dict(zip(providers, results, strict=True))
    )


async def _recommend(
    analysis: EmotionAnalysis,
    answers: UserAnswers,
    llm: LLMProvider,
    provider: ContentProvider,
    seen: Collection[str],
) -> list[AnyCandidate]:
    chosen = await _choose(analysis, answers, llm, provider, seen)
    return await translate_overviews(await provider.complete(chosen), llm)


async def _choose(
    analysis: EmotionAnalysis,
    answers: UserAnswers,
    llm: LLMProvider,
    provider: ContentProvider,
    seen: Collection[str],
) -> list[AnyCandidate]:
    """Choose content in one category; empty if there are no candidates."""
    candidates = await provider.search_candidates(analysis, answers, seen)
    if not candidates:
        return []
    if not provider.llm_selects:
        return _first(await keep_fitting_songs(candidates, analysis, answers, llm))

    try:
        selection = await llm.select(analysis, answers, candidates)
    except LLMError as error:
        # Also when the provider blocks the answer: the user's text is not in this
        # request, so a block says nothing about the user.
        logger.warning("Selection failed, using the first candidates: %s", error)
        return _first(candidates)

    chosen = _chosen(selection, candidates)
    if not chosen:
        logger.warning("Selection has no known candidate, using the first ones")
    # The LLM may choose fewer; the next best candidates follow the rules too.
    # They have no reason.
    keys = {candidate.key for candidate in chosen}
    return _first([*chosen, *(c for c in candidates if c.key not in keys)])


def _chosen(
    selection: Selection, candidates: Sequence[AnyCandidate]
) -> list[AnyCandidate]:
    """Match the picks to our candidates; unknown and repeated numbers are dropped."""
    chosen: dict[int, AnyCandidate] = {}
    for pick in selection.picks:
        if 1 <= pick.number <= len(candidates) and pick.number not in chosen:
            reason = pick.reason.strip()
            shown = reason if 0 < len(reason) <= MAX_REASON_LENGTH else None
            candidate = candidates[pick.number - 1]
            chosen[pick.number] = candidate.model_copy(update={"reason": shown})
    return list(chosen.values())


def _first(candidates: Sequence[AnyCandidate]) -> list[AnyCandidate]:
    """The first candidates: they follow the rules and the best ones come first."""
    return list(candidates[:MAX_PICKS])
