import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest
from google.genai import errors, types

from app.llm import gemini
from app.llm.base import LLMBlockedError, LLMError
from app.llm.gemini import GeminiProvider
from app.llm.prompts import SELECTION_SYSTEM_PROMPT, TRANSLATION_SYSTEM_PROMPT
from app.schemas.analysis import Emotion
from app.schemas.answers import Direction, TimeBudget, UserAnswers
from app.schemas.recommendation import Selection
from tests.fakes import ANALYSIS_DATA, make_analysis, make_film

pytestmark = pytest.mark.anyio

VALID_ANSWER = json.dumps(ANALYSIS_DATA)
USER_TEXT = "private user text"


def answer(
    text: str | None,
    finish_reason: types.FinishReason = types.FinishReason.STOP,
) -> types.GenerateContentResponse:
    """Build a fake Gemini response."""
    parts = [types.Part(text=text)] if text is not None else None
    candidate = types.Candidate(
        content=types.Content(role="model", parts=parts),
        finish_reason=finish_reason,
    )
    return types.GenerateContentResponse(candidates=[candidate])


def blocked_prompt() -> types.GenerateContentResponse:
    """Build a fake response where Gemini refused to read the prompt."""
    feedback = types.GenerateContentResponsePromptFeedback(
        block_reason=types.BlockedReason.SAFETY
    )
    return types.GenerateContentResponse(prompt_feedback=feedback)


def make_provider(*results: object) -> tuple[GeminiProvider, AsyncMock]:
    """Return a provider whose fake client gives the results in order.

    A result can be a response, or an exception to raise.
    """
    generate = AsyncMock(side_effect=results)
    client = MagicMock()
    client.aio.models.generate_content = generate
    return GeminiProvider(client, model="test-model"), generate


async def test_valid_answer_is_returned() -> None:
    provider, generate = make_provider(answer(VALID_ANSWER))

    analysis = await provider.analyze(USER_TEXT)

    assert analysis.primary_emotion is Emotion.SADNESS
    assert analysis.risk_flag is False
    generate.assert_awaited_once()


async def test_request_uses_text_model_and_schema() -> None:
    provider, generate = make_provider(answer(VALID_ANSWER))

    await provider.analyze(USER_TEXT)

    assert generate.await_args is not None
    kwargs = generate.await_args.kwargs
    assert kwargs["model"] == "test-model"
    assert kwargs["contents"] == USER_TEXT
    assert kwargs["config"].response_mime_type == "application/json"


@pytest.mark.parametrize("bad_answer", ["not json", "{}", None])
async def test_bad_answer_is_retried_once(bad_answer: str | None) -> None:
    provider, generate = make_provider(answer(bad_answer), answer(VALID_ANSWER))

    analysis = await provider.analyze(USER_TEXT)

    assert analysis.primary_emotion is Emotion.SADNESS
    assert generate.await_count == 2


async def test_two_bad_answers_raise_error() -> None:
    provider, generate = make_provider(answer("{}"), answer("{}"))

    with pytest.raises(LLMError):
        await provider.analyze(USER_TEXT)

    assert generate.await_count == 2


async def test_blocked_prompt_raises_blocked_error() -> None:
    provider, generate = make_provider(blocked_prompt())

    with pytest.raises(LLMBlockedError):
        await provider.analyze(USER_TEXT)

    generate.assert_awaited_once()


async def test_blocked_answer_raises_blocked_error() -> None:
    provider, generate = make_provider(
        answer(None, finish_reason=types.FinishReason.SAFETY)
    )

    with pytest.raises(LLMBlockedError):
        await provider.analyze(USER_TEXT)

    generate.assert_awaited_once()


async def test_api_error_raises_error_without_retry() -> None:
    quota_error = errors.ClientError(
        429, {"error": {"code": 429, "message": "quota", "status": "EXHAUSTED"}}
    )
    provider, generate = make_provider(quota_error)

    with pytest.raises(LLMError) as exc_info:
        await provider.analyze(USER_TEXT)

    assert not isinstance(exc_info.value, LLMBlockedError)
    assert "429" in str(exc_info.value)
    generate.assert_awaited_once()


async def test_network_error_raises_error_without_retry() -> None:
    provider, generate = make_provider(httpx2.ConnectError("connection refused"))

    with pytest.raises(LLMError) as exc_info:
        await provider.analyze(USER_TEXT)

    assert not isinstance(exc_info.value, LLMBlockedError)
    generate.assert_awaited_once()


async def test_error_message_does_not_contain_user_text() -> None:
    provider, _ = make_provider(answer("{}"), answer("{}"))

    with pytest.raises(LLMError) as exc_info:
        await provider.analyze(USER_TEXT)

    assert USER_TEXT not in str(exc_info.value)


async def test_request_retries_temporary_errors_once() -> None:
    provider, generate = make_provider(answer(VALID_ANSWER))

    await provider.analyze(USER_TEXT)

    assert generate.await_args is not None
    retry = generate.await_args.kwargs["config"].http_options.retry_options
    assert retry.attempts == 2
    assert retry.http_status_codes == [503, 504]


async def test_slow_answer_raises_error_without_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def never_answers(**kwargs: object) -> None:
        await asyncio.sleep(10)

    monkeypatch.setattr(gemini, "REQUEST_TIMEOUT_SECONDS", 0.01)
    provider, generate = make_provider()
    generate.side_effect = never_answers

    with pytest.raises(LLMError):
        await provider.analyze(USER_TEXT)

    generate.assert_awaited_once()


# --- select (shares request and error handling with analyze) ---

ANSWERS = UserAnswers(direction=Direction.LEAVE, time=TimeBudget.SHORT)
VALID_SELECTION = json.dumps({"picks": [{"number": 1, "reason": "Neden"}]})


async def select(provider: GeminiProvider) -> Selection:
    return await provider.select(make_analysis(), ANSWERS, [make_film(1)])


async def test_selection_is_returned() -> None:
    provider, generate = make_provider(answer(VALID_SELECTION))

    selection = await select(provider)

    assert [pick.number for pick in selection.picks] == [1]
    assert generate.await_args is not None
    config = generate.await_args.kwargs["config"]
    assert config.system_instruction == SELECTION_SYSTEM_PROMPT
    assert config.response_schema is Selection


async def test_selection_with_no_picks_is_retried_once() -> None:
    provider, generate = make_provider(answer('{"picks": []}'), answer(VALID_SELECTION))

    await select(provider)

    assert generate.await_count == 2


async def test_translations_are_returned() -> None:
    body = {"translations": [{"number": 1, "text": "Bir antrenör."}]}
    provider, generate = make_provider(answer(json.dumps(body)))

    result = await provider.translate(["A coach."])

    assert result.translations[0].text == "Bir antrenör."
    assert generate.await_args is not None
    kwargs = generate.await_args.kwargs
    assert json.loads(kwargs["contents"]) == [{"number": 1, "text": "A coach."}]
    assert kwargs["config"].system_instruction == TRANSLATION_SYSTEM_PROMPT
