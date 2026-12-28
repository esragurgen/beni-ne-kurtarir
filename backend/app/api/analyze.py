import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.limits import LIMIT_RESPONSES, daily_limit_error, limit_person
from app.llm.base import LLMError, LLMLimitError, LLMProvider
from app.llm.factory import get_llm_provider
from app.pipeline.analysis import run_analysis
from app.schemas.api import AnalyzeRequest, AnalyzeResponse, ErrorResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/analyze",
    dependencies=[Depends(limit_person)],
    responses=LIMIT_RESPONSES
    | {
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": "The analysis cannot be done right now. Try again later.",
        }
    },
)
async def analyze(
    body: AnalyzeRequest,
    llm: Annotated[LLMProvider, Depends(get_llm_provider)],
) -> AnalyzeResponse:
    """Analyze the user's text. Returns an analysis or a support answer."""
    try:
        return await run_analysis(body.text, llm)
    except LLMLimitError as error:
        logger.warning("%s", error)
        raise daily_limit_error() from error
    except LLMError as error:
        # LLMError messages never contain the user's text, so this is safe to log.
        logger.warning("Analysis failed: %s", error)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="analysis_unavailable",
        ) from error
