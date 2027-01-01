"""Check our genre, theme and topic ids against the real TMDb API.

Prints the genre lists and the name of every theme and topic keyword, so a
keyword that TMDb renamed or removed is easy to see.

Run from the backend folder:

    uv run python -m scripts.try_tmdb

This uses the TMDb token in .env and makes real requests.
"""

import asyncio
import io
import sys

from app.config import get_settings
from app.providers.tmdb import (
    FILM_GENRE_IDS,
    THEME_KEYWORD_IDS,
    TOPIC_KEYWORD_IDS,
    Genre,
    TMDbClient,
    TMDbError,
    create_http_client,
)


def print_genres(label: str, genres: list[Genre]) -> None:
    print(f"--- {label}")
    for genre in genres:
        print(f"{genre.id:>6}  {genre.name}")


def check_mapping(movie: list[Genre], tv: list[Genre]) -> None:
    """Print every FILM_GENRE_IDS id that TMDb no longer knows."""
    movie_ids = {genre.id for genre in movie}
    tv_ids = {genre.id for genre in tv}
    problems = []
    for film_genre, ids in FILM_GENRE_IDS.items():
        if ids.movie not in movie_ids:
            problems.append(f"{film_genre}: movie id {ids.movie} not found")
        if ids.tv is not None and ids.tv not in tv_ids:
            problems.append(f"{film_genre}: tv id {ids.tv} not found")

    print("--- Mapping check")
    print("\n".join(problems) if problems else "OK: every id exists on TMDb")


async def check_keywords(client: TMDbClient) -> None:
    """Print the name of every theme and topic keyword, or why it failed."""
    print("--- Theme and topic keywords")
    for theme, ids in [*THEME_KEYWORD_IDS.items(), *TOPIC_KEYWORD_IDS.items()]:
        keyword_ids = sorted(ids)
        found = await asyncio.gather(
            *(client.keyword(i) for i in keyword_ids), return_exceptions=True
        )
        for keyword_id, keyword in zip(keyword_ids, found, strict=True):
            name = keyword.name if not isinstance(keyword, BaseException) else keyword
            print(f"{theme:<17} {keyword_id:>7}  {name}")


async def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):  # Windows consoles default to cp1254
        sys.stdout.reconfigure(encoding="utf-8")
    settings = get_settings()
    token = settings.tmdb_read_access_token.get_secret_value()

    async with create_http_client(token) as http:
        client = TMDbClient(http)
        try:
            movie = await client.movie_genres()
            tv = await client.tv_genres()
        except TMDbError as error:
            print(f"ERROR: {error}")
            return

        print_genres("Movie genres", movie)
        print_genres("TV genres", tv)
        check_mapping(movie, tv)
        await check_keywords(client)


if __name__ == "__main__":
    asyncio.run(main())
