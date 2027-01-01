from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import analyze, recommend
from app.config import get_settings
from app.llm.factory import get_llm_provider
from app.providers.factory import open_content_providers


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Keep the HTTP clients open while the app runs.

    Reading the settings here also stops the app at startup if one is missing.
    """
    async with open_content_providers(get_settings(), get_llm_provider()) as providers:
        app.state.content_providers = providers
        yield


app = FastAPI(title="Beni Ne Kurtarır?", lifespan=lifespan)
app.include_router(analyze.router)
app.include_router(recommend.router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
