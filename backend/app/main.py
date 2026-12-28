from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from app.api import analyze, recommend
from app.config import get_settings
from app.providers.factory import open_content_providers


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Keep the HTTP clients open while the app runs.

    Reading the settings here also stops the app at startup if one is missing.
    """
    async with open_content_providers(get_settings()) as providers:
        app.state.content_providers = providers
        yield


app = FastAPI(title="Beni Ne Kurtarır?", lifespan=lifespan)
app.include_router(analyze.router)
app.include_router(recommend.router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/debug/address", include_in_schema=False)
async def debug_address(request: Request) -> dict[str, str | None]:
    """Temporary: show callers how their own address arrives through the proxies."""
    names = ("x-forwarded-for", "cf-connecting-ip", "true-client-ip", "x-real-ip")
    return {name: request.headers.get(name) for name in names} | {
        "peer": request.client.host if request.client else None
    }
