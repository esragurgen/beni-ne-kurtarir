import asyncio
from collections.abc import Sequence

import httpx2
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

from app.llm.base import LLMBlockedError, LLMError
from app.llm.prompts import (
    ANALYSIS_SYSTEM_PROMPT,
    LYRICS_SYSTEM_PROMPT,
    SELECTION_SYSTEM_PROMPT,
    SONGS_SYSTEM_PROMPT,
    TRANSLATION_SYSTEM_PROMPT,
    lyrics_content,
    selection_content,
    songs_content,
    translation_content,
)
from app.schemas.analysis import EmotionAnalysis
from app.schemas.answers import UserAnswers
from app.schemas.candidate import Candidate
from app.schemas.recommendation import (
    LyricsVerdicts,
    Selection,
    SongSuggestions,
    Translations,
)

# One normal attempt plus one retry when the answer does not match the schema.
MAX_ATTEMPTS = 2

# Longest time to wait for one answer, including Gemini's own retry below.
REQUEST_TIMEOUT_SECONDS = 30

# Gemini retries once by itself when it is temporarily unavailable.
TEMPORARY_ERROR_RETRY = types.HttpRetryOptions(attempts=2, http_status_codes=[503, 504])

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

    async def analyze(self, text: str) -> EmotionAnalysis:
        return await self._generate(ANALYSIS_SYSTEM_PROMPT, text, EmotionAnalysis)

    async def select(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        candidates: Sequence[Candidate],
    ) -> Selection:
        content = selection_content(analysis, answers, candidates)
        return await self._generate(SELECTION_SYSTEM_PROMPT, content, Selection)

    async def translate(self, texts: Sequence[str]) -> Translations:
        content = translation_content(texts)
        return await self._generate(TRANSLATION_SYSTEM_PROMPT, content, Translations)

    async def suggest_songs(
        self,
        analysis: EmotionAnalysis,
        answers: UserAnswers,
        seen: Sequence[str],
    ) -> SongSuggestions:
        content = songs_content(analysis, answers, seen)
        return await self._generate(SONGS_SYSTEM_PROMPT, content, SongSuggestions)

    async def check_lyrics(self, lyrics: Sequence[str]) -> LyricsVerdicts:
        content = lyrics_content(lyrics)
        return await self._generate(LYRICS_SYSTEM_PROMPT, content, LyricsVerdicts)

    async def _generate[T: BaseModel](
        self, system_prompt: str, content: str, schema: type[T]
    ) -> T:
        """Ask Gemini for an answer that matches the schema."""
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            response_mime_type="application/json",
            response_schema=schema,
            http_options=types.HttpOptions(retry_options=TEMPORARY_ERROR_RETRY),
        )
        for _ in range(MAX_ATTEMPTS):
            try:
                async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
                    response = await self._client.aio.models.generate_content(
                        model=self._model, contents=content, config=config
                    )
            except TimeoutError as error:
                raise LLMError("Gemini did not answer in time") from error
            except errors.APIError as error:
                raise LLMError(f"Gemini request failed ({error.code})") from error
            except httpx2.TransportError as error:
                # Network problems, e.g. no internet. google-genai uses httpx2.
                raise LLMError("Could not reach Gemini") from error

            if _is_blocked(response):
                raise LLMBlockedError("Gemini refused to answer")

            if response.text is None:
                continue  # empty answer, try again

            try:
                return schema.model_validate_json(response.text)
            except ValidationError:
                continue  # answer does not match the schema, try again

        raise LLMError(f"No valid answer after {MAX_ATTEMPTS} attempts")


def _is_blocked(response: types.GenerateContentResponse) -> bool:
    """Return True if Gemini blocked the request or its answer."""
    if response.prompt_feedback and response.prompt_feedback.block_reason:
        return True
    if not response.candidates:
        return False
    return response.candidates[0].finish_reason in BLOCKED_FINISH_REASONS
