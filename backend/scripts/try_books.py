"""Check every book genre on the real Hardcover API, and a few covers on Google Books.

Run from the backend folder:

    uv run python -m scripts.try_books

This uses the keys in .env. The client waits to stay below Hardcover's limits, so
this takes about a minute and a half.
"""

import asyncio
import io
import sys

from app.config import get_settings
from app.providers import google_books, hardcover
from app.providers.book import BookProvider, is_allowed
from app.rules.book import EXCLUDED_WHEN_LEAVING, BookRules
from app.rules.sensitive import SensitiveTheme
from app.schemas.analysis import BookGenre
from app.schemas.candidate import BookCandidate

MIN_BOOKS = 8

# What the rules leave out when the user wants to leave the feeling.
LEAVING = BookRules(EXCLUDED_WHEN_LEAVING, frozenset(SensitiveTheme), genres=[])


async def check(
    client: hardcover.HardcoverClient, genre: BookGenre
) -> list[BookCandidate]:
    try:
        books = await client.popular_books(genre)
    except hardcover.HardcoverError as error:
        print(f"PROBLEM {genre}: {error}")
        return []
    turkish = [book for book in books if book.has_turkish_edition]
    allowed = [book for book in turkish if is_allowed(book, LEAVING)]
    status = "OK " if len(allowed) >= MIN_BOOKS else "FEW"
    sample = "; ".join(f"{b.title} ({b.author})" for b in allowed[:6])
    print(
        f"{status} {genre}: {len(books)} books, {len(turkish)} in Turkish, "
        f"{len(allowed)} for leaving: {sample}"
    )
    return turkish


async def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):  # Windows consoles default to cp1254
        sys.stdout.reconfigure(encoding="utf-8")
    settings = get_settings()
    async with (
        hardcover.create_http_client(
            settings.hardcover_api_token.get_secret_value()
        ) as hardcover_http,
        google_books.create_http_client(
            settings.google_books_api_key.get_secret_value()
        ) as google_http,
    ):
        client = hardcover.HardcoverClient(hardcover_http)
        provider = BookProvider(client, google_books.GoogleBooksClient(google_http))
        sample: list[BookCandidate] = []
        for genre in BookGenre:
            sample += (await check(client, genre))[:1]
        print("--- Covers")
        for book in await provider.complete(sample):
            print(f"{'cover' if book.image_url else '-----'} {book.title} {book.url}")


if __name__ == "__main__":
    asyncio.run(main())
