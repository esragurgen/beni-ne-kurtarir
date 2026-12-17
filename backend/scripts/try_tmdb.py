"""Fetch the movie and TV genre lists from the real TMDb API and print them.

Run from the backend folder:

    uv run python -m scripts.try_tmdb

This uses the TMDb token in .env and makes real requests.
"""

import asyncio

from app.config import get_settings
from app.providers.tmdb import TMDbClient, TMDbError, create_http_client


async def main() -> None:
    settings = get_settings()
    token = settings.tmdb_read_access_token.get_secret_value()

    async with create_http_client(token) as http:
        client = TMDbClient(http)
        for label, fetch in [
            ("Movie genres", client.movie_genres),
            ("TV genres", client.tv_genres),
        ]:
            print(f"--- {label}")
            try:
                genres = await fetch()
            except TMDbError as error:
                print(f"ERROR: {error}")
                continue
            for genre in genres:
                print(f"{genre.id:>6}  {genre.name}")


if __name__ == "__main__":
    asyncio.run(main())
