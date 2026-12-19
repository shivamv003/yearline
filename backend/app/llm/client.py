import asyncio
import json
import logging
import random
import time
from collections import deque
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
log = logging.getLogger("yearline")


def block(context: Context) -> str:
    data = context.model_dump_json().replace("<", r"\u003c").replace(">", r"\u003e")
    return "<UNTRUSTED_DATA>\n" + data + "\n</UNTRUSTED_DATA>"


class Gemini:
    def __init__(self, settings: Settings):
        from google import genai

        if not settings.gemini_api_key.get_secret_value():
            raise RuntimeError("Set GEMINI_API_KEY or use LLM_MODE=fake.")
        self.config = settings
        self.client = genai.Client(api_key=settings.gemini_api_key.get_secret_value()).aio
        self.gate = asyncio.Semaphore(3)
        self.calls: deque[float] = deque()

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
            if task in {"tag", "route"}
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
                async with self.gate, asyncio.timeout(35):
                    self.reserve_call()
                    response = await self.client.models.generate_content(
                        model=model, contents=block(context), config=config
                    )
                usage = response.usage_metadata
                log.info(
                    json.dumps({"task": task, "tokens": usage.total_token_count if usage else None})
                )
                return schema.model_validate_json(response.text or "")
            except (
                errors.APIError,
                httpx.HTTPError,
                TimeoutError,
                ValidationError,
                ValueError,
            ) as exc:
                if isinstance(exc, errors.APIError) and exc.code in {400, 401, 403, 404}:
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
            + len(json.dumps(schema.model_json_schema()))
        ) // 3 + OUTPUT_LIMIT
        if self.state.tokens + cost > self.limit:
            raise Problem(
                "budget",
                "This session has reached its model budget. Existing results are still available.",
                429,
            )
        self.state.tokens += cost
        return await self.client.generate(schema, context)
