from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from app.llm.base import LLMBlockedError, LLMError
from app.llm.prompts import ANALYSIS_SYSTEM_PROMPT
from app.schemas.analysis import EmotionAnalysis

# One normal attempt plus one retry when the answer does not match the schema.
MAX_ATTEMPTS = 2

# Finish reasons that mean the model refused to answer.
BLOCKED_FINISH_REASONS = {
    types.FinishReason.SAFETY,
    types.FinishReason.PROHIBITED_CONTENT,
    types.FinishReason.BLOCKLIST,
    types.FinishReason.SPII,
}


class GeminiProvider:
    """LLMProvider implementation that uses Google's Gemini models."""

    def __init__(self, client: genai.Client, model: str) -> None:
        self._client = client
        self._model = model
        self._config = types.GenerateContentConfig(
            system_instruction=ANALYSIS_SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=EmotionAnalysis,
        )

    async def analyze(self, text: str) -> EmotionAnalysis:
        for _ in range(MAX_ATTEMPTS):
            try:
                response = await self._client.aio.models.generate_content(
                    model=self._model, contents=text, config=self._config
                )
            except errors.APIError as error:
                raise LLMError(f"Gemini request failed ({error.code})") from error

            if _is_blocked(response):
                raise LLMBlockedError("Gemini refused to analyze the text")

            if response.text is None:
                continue  # empty answer, try again

            try:
                return EmotionAnalysis.model_validate_json(response.text)
            except ValidationError:
                continue  # answer does not match the schema, try again

        raise LLMError(f"No valid analysis after {MAX_ATTEMPTS} attempts")


def _is_blocked(response: types.GenerateContentResponse) -> bool:
    """Return True if Gemini blocked the request or its answer."""
    if response.prompt_feedback and response.prompt_feedback.block_reason:
        return True
    if not response.candidates:
        return False
    return response.candidates[0].finish_reason in BLOCKED_FINISH_REASONS
