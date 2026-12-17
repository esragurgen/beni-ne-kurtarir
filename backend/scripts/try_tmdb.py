"""Fetch the genre lists from the real TMDb API and check FILM_GENRE_IDS against them.

Run from the backend folder:

    uv run python -m scripts.try_tmdb

This uses the TMDb token in .env and makes real requests.
"""

import asyncio

from app.config import get_settings
from app.providers.tmdb import (
    FILM_GENRE_IDS,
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


async def main() -> None:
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


if __name__ == "__main__":
    asyncio.run(main())
