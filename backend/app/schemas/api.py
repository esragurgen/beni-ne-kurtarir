from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.analysis import EmotionAnalysis

# Longest text we send to the LLM. Limits cost and misuse.
MAX_TEXT_LENGTH = 2000


class AnalyzeRequest(BaseModel):
    """Body of POST /analyze."""

    model_config = ConfigDict(hide_input_in_errors=True)  # contains user feelings

    text: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=MAX_TEXT_LENGTH
        ),
    ]


class AnalysisResponse(BaseModel):
    """Normal answer: the analysis can be shown to the user."""

    type: Literal["analysis"] = "analysis"
    analysis: EmotionAnalysis


class SupportResponse(BaseModel):
    """Crisis answer: the frontend shows a support message instead of suggestions.

    It carries no analysis on purpose; the message itself lives in the frontend.
    """

    type: Literal["support"] = "support"


class ErrorResponse(BaseModel):
    """Answer when the analysis cannot be done right now (HTTP 503)."""

    detail: Literal["analysis_unavailable"]


# One of the two answers; the "type" field tells which one it is.
AnalyzeResponse = Annotated[
    AnalysisResponse | SupportResponse, Field(discriminator="type")
]
