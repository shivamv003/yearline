import asyncio
import json
import logging
import random
import time
from collections import deque
from functools import cache
from pathlib import Path
from typing import Protocol

import httpx
from pydantic import ValidationError

from app.core.config import Problem, Settings
from app.domain.models import Model, Review
from app.llm.schemas import TASKS, Context


class LLMClient(Protocol):
    async def generate[T: Model](self, schema: type[T], context: Context) -> T: ...


PROMPTS = {
    p.name.split(".")[0]: p.read_text(encoding="utf-8")
    for p in Path(__file__).with_name("prompts").glob("*.v1.txt")
}
OUTPUT_LIMIT = 4096
ATTEMPTS = 3
REQUEST_TIMEOUT = 25
PRIMARY_COOLDOWN = 90
log = logging.getLogger("yearline")


def block(context: Context) -> str:
    data = (
        context.model_dump_json(exclude_unset=True).replace("<", r"\u003c").replace(">", r"\u003e")
    )
    return "<UNTRUSTED_DATA>\n" + data + "\n</UNTRUSTED_DATA>"


@cache
def schema_size(schema: type[Model]) -> int:
    return len(json.dumps(schema.model_json_schema()))


class Gemini:
    def __init__(self, settings: Settings):
        from google import genai
        from google.genai import types

        if not settings.gemini_api_key.get_secret_value():
            raise RuntimeError("Set GEMINI_API_KEY or use LLM_MODE=fake.")
        self.config = settings
        # Own retries here so each network attempt counts toward the shared limit.
        self.client = genai.Client(
            api_key=settings.gemini_api_key.get_secret_value(),
            http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)),
        ).aio
        self.gate = asyncio.Semaphore(3)
        self.calls: deque[float] = deque()
        self.primary_retry_at = 0.0

    def reserve_call(self) -> None:
        """Bound provider attempts across all visitors to this server process."""
        limit = self.config.gemini_hourly_call_limit
        if not limit:
            return
        now = time.monotonic()
        while self.calls and self.calls[0] <= now - 3600:
            self.calls.popleft()
        if len(self.calls) >= limit:
            raise Problem(
                "hourly_limit", "The shared Gemini limit has been reached. Try again later.", 429
            )
        self.calls.append(now)

    async def generate[T: Model](self, schema: type[T], context: Context) -> T:
        from google.genai import errors, types

        task = TASKS[schema]
        model = (
            self.config.gemini_fast_model
            if task in {"tag", "route"} or time.monotonic() < self.primary_retry_at
            else self.config.gemini_strong_model
        )
        config = types.GenerateContentConfig(
            system_instruction=PROMPTS["system"] + "\n" + PROMPTS[task],
            response_mime_type="application/json",
            response_json_schema=schema.model_json_schema(),
            max_output_tokens=OUTPUT_LIMIT,
        )
        for attempt in range(ATTEMPTS):
            try:
                async with self.gate, asyncio.timeout(REQUEST_TIMEOUT):
                    self.reserve_call()
                    response = await self.client.models.generate_content(
                        model=model, contents=block(context), config=config
                    )
                usage = response.usage_metadata
                log.info(
                    json.dumps(
                        {
                            "task": task,
                            "model": model,
                            "tokens": usage.total_token_count if usage else None,
                        }
                    )
                )
                return schema.model_validate_json(response.text or "")
            except (
                errors.APIError,
                httpx.HTTPError,
                TimeoutError,
                ValidationError,
                ValueError,
            ) as exc:
                status = exc.code if isinstance(exc, errors.APIError) else None
                log.warning(
                    json.dumps(
                        {
                            "task": task,
                            "model": model,
                            "attempt": attempt + 1,
                            "error": type(exc).__name__,
                            "status": status,
                        }
                    )
                )
                if status in {400, 401, 403}:
                    break
                if model != self.config.gemini_fast_model:
                    # Avoid repeating the primary timeout on every step of a review.
                    if isinstance(exc, (TimeoutError, httpx.TimeoutException)) or status in {
                        429,
                        503,
                    }:
                        self.primary_retry_at = time.monotonic() + PRIMARY_COOLDOWN
                    model = self.config.gemini_fast_model
                elif status in {404, 429}:
                    if status == 429:
                        raise Problem(
                            "provider_limit",
                            "Gemini reached its request limit. Your entries are saved. Try again later.",
                            429,
                        ) from exc
                    break
                if attempt + 1 < ATTEMPTS:
                    await asyncio.sleep(2**attempt + random.random())
        raise Problem(
            "model_unavailable",
            "Gemini could not return a valid response. Your imported data is safe. Check configuration or retry.",
            503,
        )


class Budgeted:
    def __init__(self, client: LLMClient, state: Review, limit: int):
        self.client = client
        self.state = state
        self.limit = limit

    async def generate[T: Model](self, schema: type[T], context: Context) -> T:
        cost = (
            len(PROMPTS["system"])
            + len(PROMPTS[TASKS[schema]])
            + len(block(context).encode())
            + schema_size(schema)
        ) // 3 + OUTPUT_LIMIT
        if self.state.tokens + cost > self.limit:
            raise Problem(
                "budget",
                "This session has reached its model budget. Existing results are still available.",
                429,
            )
        self.state.tokens += cost
        return await self.client.generate(schema, context)
