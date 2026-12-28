from collections.abc import Mapping
from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request

from app.api.limits import LIMIT_RESPONSES, limit_person
from app.llm.base import LLMProvider
from app.llm.factory import get_llm_provider
from app.pipeline.recommendation import run_recommendation
from app.providers.base import ContentProvider
from app.schemas.api import RecommendRequest, RecommendResponse
from app.schemas.recommendation import Category

router = APIRouter()


def get_content_providers(request: Request) -> Mapping[Category, ContentProvider]:
    """Return the providers created at startup (see app.main.lifespan)."""
    return cast(Mapping[Category, ContentProvider], request.app.state.content_providers)


@router.post(
    "/recommend", dependencies=[Depends(limit_person)], responses=LIMIT_RESPONSES
)
async def recommend(
    body: RecommendRequest,
    llm: Annotated[LLMProvider, Depends(get_llm_provider)],
    providers: Annotated[
        Mapping[Category, ContentProvider], Depends(get_content_providers)
    ],
) -> RecommendResponse:
    """Recommend content for an analysis. Returns titles or a support answer.

    A category is empty when nothing is found. When the LLM is
    unavailable, the first titles that follow the rules are returned.
    """
    return await run_recommendation(
        body.analysis, body.answers, llm, providers, body.seen
    )
