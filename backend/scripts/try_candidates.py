"""Collect movie/TV candidates from the real TMDb API for a fixed sample analysis.

Run from the backend folder:

    uv run python -m scripts.try_candidates

Uses the TMDb token in .env. Gemini is not called: the analysis below is fixed.
"""

import asyncio
import io
import sys

from app.config import get_settings
from app.providers.film import FilmProvider
from app.providers.tmdb import TMDbClient, create_http_client
from app.rules.film import film_rules
from app.schemas.analysis import EmotionAnalysis
from app.schemas.answers import Direction, TimeBudget, UserAnswers
from tests.fakes import ANALYSIS_DATA

ANALYSIS = EmotionAnalysis.model_validate(
    ANALYSIS_DATA
    | {
        "film": {
            "genres": ["comedy", "drama"],
            "titles": [
                {
                    "title": "Manchester by the Sea",
                    "year": 2016,
                    "kind": "movie",
                },  # grief
                {"title": "Amélie", "year": 2001, "kind": "movie"},  # with accent
                {"title": "Ted Lasso", "year": 2020, "kind": "tv"},
                {"title": "After Life", "year": 2019, "kind": "tv"},  # suicide
                {"title": "A Film That Does Not Exist", "year": 2015, "kind": "movie"},
            ],
        }
    }
)


# The same analysis with different answers, to see what the rules change.
ANSWERS = [
    UserAnswers(direction=Direction.STAY, time=TimeBudget.EVENING),
    UserAnswers(direction=Direction.LEAVE, time=TimeBudget.MEDIUM),
    UserAnswers(direction=Direction.LEAVE, time=TimeBudget.SHORT),
]


async def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):  # Windows consoles default to cp1254
        sys.stdout.reconfigure(encoding="utf-8")
    token = get_settings().tmdb_read_access_token.get_secret_value()
    print("Suggested:", ", ".join(t.title for t in ANALYSIS.film.titles))
    print(f"Need: {ANALYSIS.need}, energy: {ANALYSIS.energy}")

    async with create_http_client(token) as http:
        provider = FilmProvider(TMDbClient(http))
        for answers in ANSWERS:
            rules = film_rules(ANALYSIS, answers)
            print(f"\n=== {answers.direction} / {answers.time} ===")
            print("Excluded:", ", ".join(sorted(rules.excluded_genres)))
            print("Excluded themes:", ", ".join(sorted(rules.excluded_themes)))
            print("Searched genres:", ", ".join(rules.genres))
            for c in await provider.search_candidates(ANALYSIS, answers):
                source = "LLM  " if c.from_llm else "genre"
                print(f"[{source}] {c.kind:<5} {c.title} ({c.year})", c.genre_ids)


if __name__ == "__main__":
    asyncio.run(main())
