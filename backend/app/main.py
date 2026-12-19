import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.api.security import Security, error
from app.core.config import Problem, Settings
from app.llm.client import Gemini, LLMClient
from app.llm.fake import FakeLLMClient
from app.storage.repository import Repository, SQLRepository


def create_app(
    config: Settings | None = None,
    provider: LLMClient | None = None,
    storage: Repository | None = None,
) -> FastAPI:
    cfg = config or Settings()
    if cfg.render_external_url:
        origin = cfg.render_external_url.rstrip("/")
        if not origin.startswith("https://") or not origin.endswith(".onrender.com"):
            raise ValueError("Invalid Render origin")
        cfg = cfg.model_copy(update={"origins": [origin], "secure_cookie": True})
    for name in (
        "httpx",
        "httpcore",
        "google_genai",
        "google.genai",
        "uvicorn.access",
        "sqlalchemy.engine",
    ):
        logging.getLogger(name).setLevel(logging.CRITICAL)
    logger = logging.getLogger("yearline")
    if not logger.handlers:
        logger.addHandler(logging.StreamHandler())
    logger.setLevel(logging.INFO)
    repo = storage or SQLRepository(cfg.database_url, time.time, cfg.ttl_hours * 3600)
    model = provider or (Gemini(cfg) if cfg.llm_mode == "gemini" else FakeLLMClient())

    async def sweep() -> None:
        while True:
            await asyncio.sleep(600)
            await repo.cleanup()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await repo.start()
        task = asyncio.create_task(sweep())
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            await repo.close()
            if isinstance(model, Gemini):
                await model.client.aclose()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/healthz")
    async def health() -> dict[str, str]:
        return {"status": "ok", "mode": cfg.llm_mode}

    app.add_middleware(Security, settings=cfg)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(Problem)
    async def problem(_: Request, exc: Problem) -> JSONResponse:
        return error(exc)

    @app.exception_handler(RequestValidationError)
    async def validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        return error(
            Problem("invalid_request", "Check the input format, length and required fields.")
        )

    app.include_router(router(repo, model, cfg))
    dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True))
    return app


app = create_app()
