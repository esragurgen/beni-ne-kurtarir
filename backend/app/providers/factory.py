from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager

from app.config import Settings
from app.llm.base import LLMProvider
from app.providers import deezer, google_books, hardcover, lrclib, tmdb
from app.providers.base import ContentProvider
from app.providers.book import BookProvider
from app.providers.film import FilmProvider
from app.providers.music import MusicProvider
from app.schemas.recommendation import Category


@asynccontextmanager
async def open_content_providers(
    settings: Settings, llm: LLMProvider
) -> AsyncIterator[Mapping[Category, ContentProvider]]:
    """Create the provider of every category; close their HTTP clients at the end."""
    tmdb_token = settings.tmdb_read_access_token.get_secret_value()
    hardcover_token = settings.hardcover_api_token.get_secret_value()
    google_key = settings.google_books_api_key.get_secret_value()
    async with (
        tmdb.create_http_client(tmdb_token) as tmdb_http,
        deezer.create_http_client() as deezer_http,
        lrclib.create_http_client() as lrclib_http,
        hardcover.create_http_client(hardcover_token) as hardcover_http,
        google_books.create_http_client(google_key) as google_http,
    ):
        yield {
            Category.FILM: FilmProvider(tmdb.TMDbClient(tmdb_http)),
            Category.MUSIC: MusicProvider(
                llm,
                deezer.DeezerClient(deezer_http),
                lrclib.LrclibClient(lrclib_http),
            ),
            Category.BOOK: BookProvider(
                hardcover.HardcoverClient(hardcover_http),
                google_books.GoogleBooksClient(google_http),
            ),
        }
