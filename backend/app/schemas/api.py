from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.analysis import EmotionAnalysis
from app.schemas.answers import UserAnswers
from app.schemas.candidate import MAX_KEY_LENGTH, AnyCandidate
from app.schemas.recommendation import Category

# Longest text we send to the LLM. Limits cost and misuse.
MAX_TEXT_LENGTH = 2000

UserText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TEXT_LENGTH),
]


class AnalyzeRequest(BaseModel):
    """Body of POST /analyze."""

    model_config = ConfigDict(hide_input_in_errors=True)  # contains user feelings

    text: UserText


# Limits for the list of titles that were already shown.
MAX_SEEN = 500
SeenKey = Annotated[str, StringConstraints(max_length=MAX_KEY_LENGTH)]


class RecommendRequest(BaseModel):
    """Body of POST /recommend.

    Nothing is stored between requests, so the client sends the analysis
    from POST /analyze back with the user's answers. The user's text is not
    needed: it goes to the LLM only once, in POST /analyze.
    """

    model_config = ConfigDict(hide_input_in_errors=True)  # contains user feelings

    analysis: EmotionAnalysis
    answers: UserAnswers
    # Keys of the titles the user has already seen; they are not returned again.
    seen: dict[Category, Annotated[list[SeenKey], Field(max_length=MAX_SEEN)]] = {}


class AnalysisResponse(BaseModel):
    """Normal answer: the analysis can be shown to the user."""

    type: Literal["analysis"] = "analysis"
    analysis: EmotionAnalysis


class SupportResponse(BaseModel):
    """Crisis answer: the frontend shows a support message instead of suggestions.

    It carries no analysis on purpose; the message itself lives in the frontend.
    """

    type: Literal["support"] = "support"


class RecommendationsResponse(BaseModel):
    """Normal answer: up to MAX_PICKS titles for every category the user wants."""

    type: Literal["recommendations"] = "recommendations"
    recommendations: dict[Category, list[AnyCandidate]]


class ErrorResponse(BaseModel):
    """Answer when the analysis cannot be done right now (HTTP 503)."""

    detail: Literal["analysis_unavailable"]


class LimitResponse(BaseModel):
    """Answer when a daily limit is reached (HTTP 429)."""

    detail: Literal["daily_limit"]


# Each endpoint has two answers; the "type" field tells which one it is.
AnalyzeResponse = Annotated[
    AnalysisResponse | SupportResponse, Field(discriminator="type")
]

RecommendResponse = Annotated[
    RecommendationsResponse | SupportResponse, Field(discriminator="type")
]
