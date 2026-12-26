"""Run the whole flow with the real Gemini, TMDb and Deezer APIs and print the result.

Run from the backend folder:

    uv run python -m scripts.try_recommend

This uses the keys in .env. Each sample makes two Gemini requests (counted in
the free tier quota). Samples run at the same time.
"""

import asyncio
import io
import sys
import time

from app.config import get_settings
from app.llm.base import LLMError, LLMProvider
from app.llm.factory import get_llm_provider
from app.pipeline.analysis import run_analysis
from app.pipeline.recommendation import run_recommendation
from app.providers.base import ContentProvider
from app.providers.factory import open_content_providers
from app.schemas.answers import Direction, TimeBudget, UserAnswers
from app.schemas.api import AnalysisResponse, RecommendationsResponse
from app.schemas.candidate import MusicCandidate
from app.schemas.recommendation import Category

SAMPLES = [
    (
        "Bugün çok yorgunum, kimse beni anlamıyor gibi hissediyorum.",
        UserAnswers(direction=Direction.STAY, time=TimeBudget.EVENING),
    ),
    (
        "Yarın sınavım var, hiçbir şeye yetişemeyeceğim diye ödüm kopuyor.",
        UserAnswers(direction=Direction.LEAVE, time=TimeBudget.SHORT),
    ),
    (
        "I moved to a new city and I don't know anyone here yet.",
        UserAnswers(direction=Direction.LEAVE, time=TimeBudget.MEDIUM),
    ),
]


async def try_sample(
    text: str,
    answers: UserAnswers,
    llm: LLMProvider,
    providers: dict[Category, ContentProvider],
) -> str:
    """Return the printable result of one sample."""
    lines = [f"=== {text}", f"{answers.direction} / {answers.time}"]
    start = time.perf_counter()
    try:
        analyzed = await run_analysis(text, llm)
    except LLMError as error:
        return "\n".join([*lines, f"ANALYSIS ERROR: {error}"])
    if not isinstance(analyzed, AnalysisResponse):
        return "\n".join([*lines, "SUPPORT"])
    analysis = analyzed.analysis
    lines.append(f"{analysis.primary_emotion}, need: {analysis.need}")
    lines.append(f"analysis: {time.perf_counter() - start:.1f} s")

    start = time.perf_counter()
    result = await run_recommendation(text, analysis, answers, llm, providers)
    lines.append(f"recommendation: {time.perf_counter() - start:.1f} s")
    if not isinstance(result, RecommendationsResponse):
        return "\n".join([*lines, "SUPPORT"])
    for category, recommendations in result.recommendations.items():
        for r in recommendations:
            lines.append(f"[{category}] {r.item.title} ({r.item.year}) {r.item.url}")
            if isinstance(r.item, MusicCandidate):
                lines.append(f"    {r.item.artist}, mood: {r.item.mood}")
            else:
                lines.append(f"    {r.reason}")
    return "\n".join(lines)


async def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):  # Windows consoles default to cp1254
        sys.stdout.reconfigure(encoding="utf-8")
    llm = get_llm_provider()
    async with open_content_providers(get_settings()) as providers:
        results = await asyncio.gather(
            *(try_sample(t, a, llm, dict(providers)) for t, a in SAMPLES)
        )
    print("\n\n".join(results))


if __name__ == "__main__":
    asyncio.run(main())
