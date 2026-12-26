from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager

from app.config import Settings
from app.providers import deezer, tmdb
from app.providers.base import ContentProvider
from app.providers.film import FilmProvider
from app.providers.music import MusicProvider
from app.schemas.recommendation import Category


@asynccontextmanager
async def open_content_providers(
    settings: Settings,
) -> AsyncIterator[Mapping[Category, ContentProvider]]:
    """Create the provider of every category; close their HTTP clients at the end."""
    tmdb_token = settings.tmdb_read_access_token.get_secret_value()
    async with (
        tmdb.create_http_client(tmdb_token) as tmdb_http,
        deezer.create_http_client() as deezer_http,
    ):
        yield {
            Category.FILM: FilmProvider(tmdb.TMDbClient(tmdb_http)),
            Category.MUSIC: MusicProvider(deezer.DeezerClient(deezer_http)),
        }
