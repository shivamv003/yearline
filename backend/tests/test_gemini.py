import logging
from unittest.mock import AsyncMock, patch

import pytest
from google.genai import types
from pydantic import SecretStr

from app.core.config import Problem, Settings
from app.llm.client import Gemini
from app.llm.schemas import Context, Findings, Labels


async def test_gemini_adapter(caplog: pytest.LogCaptureFixture) -> None:
    cfg = Settings(gemini_api_key=SecretStr("dummy-for-adapter-test"))
    provider = Gemini(cfg)
    caplog.set_level(logging.INFO, logger="yearline")

    def reply(text: str) -> types.GenerateContentResponse:
        return types.GenerateContentResponse(
            candidates=[types.Candidate(content=types.Content(parts=[types.Part(text=text)]))],
            usage_metadata=types.GenerateContentResponseUsageMetadata(total_token_count=13),
        )

    mock = AsyncMock(side_effect=[TimeoutError(), reply('{"labels":[]}'), reply('{"insights":[]}')])
    with (
        patch("google.genai.models.AsyncModels.generate_content", mock),
        patch("app.llm.client.asyncio.sleep", new_callable=AsyncMock),
    ):
        await provider.generate(Labels, Context(question="sensitive-example"))
        await provider.generate(Findings, Context())
    assert mock.await_count == 3
    assert mock.await_args_list[1].kwargs["model"] == cfg.gemini_fast_model
    assert mock.await_args_list[2].kwargs["model"] == cfg.gemini_strong_model
    assert (
        mock.await_args_list[2].kwargs["config"].response_json_schema
        == Findings.model_json_schema()
    )
    assert (
        "13" in caplog.text
        and "sensitive-example" not in caplog.text
        and "dummy-for-adapter-test" not in caplog.text
    )
    with (
        patch(
            "google.genai.models.AsyncModels.generate_content", AsyncMock(return_value=reply("{}"))
        ),
        patch("app.llm.client.asyncio.sleep", new_callable=AsyncMock),
        pytest.raises(Problem),
    ):
        await provider.generate(Labels, Context())
    await provider.client.aclose()


async def test_synthesis_timeout_retries_with_gemini_and_same_schema() -> None:
    cfg = Settings(gemini_api_key=SecretStr("test"), gemini_hourly_call_limit=4)
    provider = Gemini(cfg)
    response = types.GenerateContentResponse(
        candidates=[
            types.Candidate(content=types.Content(parts=[types.Part(text='{"insights":[]}')]))
        ]
    )
    generate = AsyncMock(side_effect=[TimeoutError(), response, response, response])
    try:
        with (
            patch("google.genai.models.AsyncModels.generate_content", generate),
            patch("app.llm.client.asyncio.sleep", new_callable=AsyncMock),
        ):
            result = await provider.generate(Findings, Context())
            await provider.generate(Findings, Context())
            provider.primary_retry_at = 0
            await provider.generate(Findings, Context())
        assert result.insights == []
        first, second, during_cooldown, recovered = generate.await_args_list
        assert first.kwargs["model"] == cfg.gemini_strong_model
        assert second.kwargs["model"] == cfg.gemini_fast_model
        assert first.kwargs["config"] == second.kwargs["config"]
        assert first.kwargs["contents"] == second.kwargs["contents"]
        assert during_cooldown.kwargs["model"] == cfg.gemini_fast_model
        assert recovered.kwargs["model"] == cfg.gemini_strong_model
        assert len(provider.calls) == 4
    finally:
        await provider.client.aclose()
