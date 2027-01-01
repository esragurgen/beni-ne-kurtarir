import asyncio
import logging
from collections.abc import Sequence

from app.llm.base import LLMError, LLMProvider
from app.schemas.candidate import AnyCandidate, BookCandidate, FilmCandidate

logger = logging.getLogger(__name__)

# The user is waiting for the recommendations; English is better than a long wait.
TRANSLATION_TIMEOUT_SECONDS = 8


async def translate_overviews(
    titles: Sequence[AnyCandidate], llm: LLMProvider
) -> list[AnyCandidate]:
    """Translate the overviews that exist only in English, in one LLM request.

    Meant for the few titles that are shown, not for all candidates. An overview
    that cannot be translated stays in English.
    """
    english = [
        title
        for title in titles
        if isinstance(title, FilmCandidate | BookCandidate)
        and title.overview_in_english
    ]
    if not english:
        return list(titles)
    try:
        async with asyncio.timeout(TRANSLATION_TIMEOUT_SECONDS):
            result = await llm.translate([title.overview for title in english])
    except (LLMError, TimeoutError) as error:
        logger.warning("Translation failed, keeping English: %r", error)
        return list(titles)

    translated: dict[str, AnyCandidate] = {}
    for item in result.translations:
        if 1 <= item.number <= len(english):
            title = english[item.number - 1]
            translated[title.key] = title.model_copy(
                update={
                    "overview": item.text,
                    "overview_in_english": False,
                    "overview_translated": True,
                }
            )
    return [translated.get(title.key, title) for title in titles]
