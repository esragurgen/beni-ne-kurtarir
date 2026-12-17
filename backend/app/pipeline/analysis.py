from app.llm.base import LLMBlockedError, LLMProvider
from app.schemas.api import AnalysisResponse, AnalyzeResponse, SupportResponse


async def run_analysis(text: str, llm: LLMProvider) -> AnalyzeResponse:
    """Analyze the text, or return a support answer if the user may be at risk.

    Other LLM errors are not handled here; the caller decides what to show.
    """
    try:
        analysis = await llm.analyze(text)
    except LLMBlockedError:
        # The provider refused the text. We cannot know why, so we stay careful.
        return SupportResponse()

    if analysis.risk_flag:
        return SupportResponse()

    return AnalysisResponse(analysis=analysis)
