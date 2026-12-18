"""Collect movie/TV candidates from the real TMDb API for a fixed sample analysis.

Run from the backend folder:

    uv run python -m scripts.try_candidates

Uses the TMDb token in .env. Gemini is not called: the analysis below is fixed.
"""

import asyncio

from app.config import get_settings
from app.providers.film import FilmProvider
from app.providers.tmdb import TMDbClient, create_http_client
from app.schemas.analysis import EmotionAnalysis
from tests.fakes import ANALYSIS_DATA

ANALYSIS = EmotionAnalysis.model_validate(
    ANALYSIS_DATA
    | {
        "film": {
            "genres": ["comedy", "drama"],
            "titles": [
                {"title": "Amelie", "year": 2001, "kind": "movie"},  # no accent
                {"title": "Amélie", "year": 2001, "kind": "movie"},  # with accent
                {"title": "Ted Lasso", "year": 2020, "kind": "tv"},
                {"title": "After Life", "year": 2019, "kind": "tv"},
                {"title": "A Film That Does Not Exist", "year": 2015, "kind": "movie"},
            ],
        }
    }
)


async def main() -> None:
    token = get_settings().tmdb_read_access_token.get_secret_value()
    async with create_http_client(token) as http:
        candidates = await FilmProvider(TMDbClient(http)).search_candidates(ANALYSIS)

    print("Suggested:", ", ".join(t.title for t in ANALYSIS.film.titles), "\n")
    for c in candidates:
        source = "LLM  " if c.from_llm else "genre"
        print(f"[{source}] {c.kind:<5} {c.title} ({c.year}) - {c.original_title}")
        print(f"        rating {c.rating}, poster: {'yes' if c.image_url else 'no'}")


if __name__ == "__main__":
    asyncio.run(main())
