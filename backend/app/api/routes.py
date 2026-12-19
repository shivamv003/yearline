import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import Field

from app.core.config import Problem, Settings
from app.domain.models import Model, Review, Text, Tone
from app.ingestion.parse import Upload, ingest, samples
from app.llm.client import Budgeted, LLMClient
from app.privacy.rules import Rule, apply, omissions
from app.services.analysis import analyze
from app.services.challenge import challenge, pin
from app.services.planner import plan
from app.services.qa import ask
from app.services.story import export, write_story
from app.storage.repository import Repository, Workspace


class DemoAccess(Model):
    email: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=64, repr=False)


# Intentionally public. Only the random session cookie identifies a review.
DEMO = DemoAccess(email="demo@yearline.example", password="YearlineDemo")


class Batch(Model):
    files: list[Upload] = Field(min_length=1, max_length=10)


class Question(Model):
    question: Text


class Dispute(Model):
    note: Text
    private: bool = True


class Pin(Model):
    version: int | None


class Adjustment(Model):
    note: str = Field(default="", max_length=800)


class Style(Model):
    tone: Tone


class SourceSearch(Model):
    page: int = Field(default=1, ge=1)
    search: str = Field(default="", max_length=100)


def source_page(ws: Workspace, page: int, search: str, ids: str = "") -> dict[str, object]:
    keys = set(ids.split(",")) if ids else set()
    needle = search.casefold()
    size = 100 if ids else 10
    start = (page - 1) * size
    items = []
    total = 0
    for row in ws.rows:
        if keys and row.id not in keys:
            continue
        if needle and needle not in (row.text + " " + row.source).casefold():
            continue
        if start <= total < start + size:
            items.append(row.model_dump(mode="json", exclude={"content_hash", "metadata"}))
        total += 1
    return {"total": total, "items": items}


def snapshot(ws: Workspace, settings: Settings) -> dict[str, object]:
    return {
        **ws.review.model_dump(mode="json", exclude={"tags", "tokens"}),
        "count": len(ws.rows),
        "mode": settings.llm_mode,
        "ttl": settings.ttl_hours,
        "omitted": omissions(ws.rows),
        "sources": sorted({r.source for r in ws.rows}),
    }


def router(repo: Repository, client: LLMClient, settings: Settings) -> APIRouter:
    api = APIRouter(prefix="/api")

    async def workspace(request: Request) -> Workspace:
        ws = await repo.load(request.state.key)
        if not ws.revision:
            raise Problem("session_required", "Sign in to start a new review.", 401)
        ws.review.notices = []
        return ws

    def model(ws: Workspace) -> LLMClient:
        return (
            Budgeted(client, ws.review, settings.token_budget)
            if settings.llm_mode == "gemini"
            else client
        )

    @asynccontextmanager
    async def generation(ws: Workspace) -> AsyncIterator[LLMClient]:
        """Retain charged calls and completed enrichment even on an invalid response."""
        previous = ws.review.tokens
        try:
            yield model(ws)
        except Problem:
            if previous != ws.review.tokens:
                await repo.save(ws)
            raise

    async def save(ws: Workspace) -> dict[str, object]:
        await repo.save(ws)
        return snapshot(ws, settings)

    @api.get("/session")
    async def session(request: Request) -> dict[str, object]:
        if request.state.has_session_cookie:
            ws = await repo.load(request.state.key)
            if ws.revision:
                ws.review.notices = []
                return {"review": snapshot(ws, settings)}
        return {"demo": DEMO.model_dump(), "mode": settings.llm_mode}

    @api.post("/login")
    async def login(request: Request, body: DemoAccess) -> dict[str, object]:
        if body.email.strip().casefold() != DEMO.email or body.password != DEMO.password:
            raise Problem("invalid_demo", "Use the demo email and password shown below.", 401)
        return await save(Workspace(request.state.key, 0, Review(), []))

    @api.get("/review")
    async def review(ws: Annotated[Workspace, Depends(workspace)]) -> dict[str, object]:
        return snapshot(ws, settings)

    @api.get("/records")
    async def records(
        ws: Annotated[Workspace, Depends(workspace)],
        page: Annotated[int, Query(ge=1)] = 1,
        search: Annotated[str, Query(max_length=100)] = "",
        ids: Annotated[str, Query(max_length=2048)] = "",
    ) -> dict[str, object]:
        return source_page(ws, page, search, ids)

    @api.post("/records/search")
    async def search_sources(
        ws: Annotated[Workspace, Depends(workspace)], body: SourceSearch
    ) -> dict[str, object]:
        # Sensitive search terms stay out of URLs and proxy access logs.
        return source_page(ws, body.page, body.search)

    async def add(ws: Workspace, files: list[Upload]) -> dict[str, object]:
        before = {r.id: r.visibility for r in ws.rows}
        ws.rows, reports = await asyncio.to_thread(ingest, files, ws.rows, settings.max_records)
        if before != {r.id: r.visibility for r in ws.rows}:
            ws.review.changed(new_data=True)
            if any(r.id in before and before[r.id] != r.visibility for r in ws.rows):
                ws.review.tags.clear()
            await repo.save(ws, write_rows=True)
        return {**snapshot(ws, settings), "reports": [r.model_dump() for r in reports]}

    @api.post("/upload")
    async def upload(
        ws: Annotated[Workspace, Depends(workspace)], body: Batch
    ) -> dict[str, object]:
        return await add(ws, body.files)

    @api.post("/sample")
    async def sample(ws: Annotated[Workspace, Depends(workspace)]) -> dict[str, object]:
        return await add(ws, await asyncio.to_thread(samples))

    @api.post("/privacy")
    async def privacy(
        ws: Annotated[Workspace, Depends(workspace)], body: Rule
    ) -> dict[str, object]:
        changed = apply(ws, body)
        if changed:
            await repo.save(ws, write_rows=True)
        return {**snapshot(ws, settings), "changed": changed}

    @api.post("/analyze")
    async def analysis(ws: Annotated[Workspace, Depends(workspace)]) -> dict[str, object]:
        if ws.review.insights:
            return snapshot(ws, settings)
        async with generation(ws) as llm:
            await analyze(ws, llm)
        return await save(ws)

    @api.post("/ask")
    async def question(
        ws: Annotated[Workspace, Depends(workspace)], body: Question
    ) -> StreamingResponse:
        async with generation(ws) as llm:
            result = await ask(ws, llm, body.question)
        state = await save(ws)

        async def stream() -> AsyncIterator[str]:
            for start in range(0, len(result.answer), 32):
                yield json.dumps({"delta": result.answer[start : start + 32]}) + "\n"
                await asyncio.sleep(0)
            yield json.dumps({"state": state}) + "\n"

        return StreamingResponse(
            stream(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
        )

    @api.post("/insights/{key}/challenge")
    async def dispute(
        ws: Annotated[Workspace, Depends(workspace)], key: str, body: Dispute
    ) -> dict[str, object]:
        async with generation(ws) as llm:
            await challenge(ws, llm, key, body.note, body.private)
        return await save(ws)

    @api.post("/insights/{key}/pin")
    async def select_version(
        ws: Annotated[Workspace, Depends(workspace)], key: str, body: Pin
    ) -> dict[str, object]:
        pin(ws, key, body.version)
        return await save(ws)

    @api.post("/plan")
    async def create_plan(
        ws: Annotated[Workspace, Depends(workspace)], body: Adjustment
    ) -> dict[str, object]:
        async with generation(ws) as llm:
            await plan(ws, llm, body.note)
        return await save(ws)

    @api.post("/story")
    async def story(ws: Annotated[Workspace, Depends(workspace)], body: Style) -> dict[str, object]:
        ws.review.story = None
        try:
            await write_story(ws, model(ws), body.tone)
        except Problem:
            await save(ws)
            raise
        return await save(ws)

    @api.get("/export/{fmt}")
    async def download(
        ws: Annotated[Workspace, Depends(workspace)], fmt: Literal["html", "md"]
    ) -> Response:
        if not ws.review.story:
            raise Problem("no_story", "Generate a public story first.", 404)
        return Response(
            export(ws.review.story, fmt == "html"),
            media_type="text/html" if fmt == "html" else "text/markdown",
            headers={"Content-Disposition": f'attachment; filename="year-in-review.{fmt}"'},
        )

    @api.delete("/review")
    async def erase(request: Request) -> dict[str, bool]:
        await repo.erase(request.state.key)
        return {"deleted": True}

    return api
