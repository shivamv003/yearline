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
