import asyncio
import hashlib
import logging
import re
import secrets
import time
from collections import OrderedDict, deque
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from app.core.config import Problem, Settings

MAX_BODY = 6_000_000
COOKIE = "yearline"
HEADERS = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cache-Control": "no-store",
}


def error(exc: Problem) -> JSONResponse:
    return JSONResponse(
        {"code": exc.code, "message": str(exc)}, status_code=exc.status, headers=HEADERS
    )


class Limits:
    MAX_KEYS = 4096

    def __init__(self, limit: int):
        self.limit = limit
        self.entries: OrderedDict[str, deque[float]] = OrderedDict()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        while self.entries and next(iter(self.entries.values()))[-1] <= now - 60:
            self.entries.popitem(last=False)
        if key not in self.entries and len(self.entries) >= self.MAX_KEYS:
            return False
        queue = self.entries.setdefault(key, deque())
        while queue and queue[0] <= now - 60:
            queue.popleft()
        if len(queue) >= self.limit:
            return False
        queue.append(now)
        self.entries.move_to_end(key)
        return True


class Security(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, settings: Settings):
        super().__init__(app)
        self.settings = settings
        self.limits = Limits(settings.requests_per_minute)
        self.locks = [asyncio.Lock() for _ in range(128)]

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        try:
            response = await self.handle(request, call_next)
        except Problem as exc:
            return error(exc)
        except Exception as exc:
            logging.getLogger("yearline").error('{"failure":"%s"}', type(exc).__name__)
            return error(
                Problem("internal", "Unable to complete this operation. Please retry.", 500)
            )
        response.headers.update(HEADERS)
        return response

    async def handle(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if not request.url.path.startswith("/api/"):
            return await call_next(request)
        origin = request.headers.get("origin")
        if origin and origin not in self.settings.origins:
            raise Problem("origin", "Origin not allowed.", 403)
        token = request.cookies.get(COOKIE, "")
        login = request.url.path == "/api/login" and request.method == "POST"
        request.state.has_session_cookie = bool(re.fullmatch("[a-f0-9]{64}", token))
        if login or not request.state.has_session_cookie:
            token = secrets.token_hex(32)
        key = hashlib.sha256(token.encode()).hexdigest()
        ip = request.client.host if request.client else "unknown"
        if not self.limits.allow("ip:" + ip) or not self.limits.allow(key):
            raise Problem("rate_limit", "Too many requests. Wait one minute.", 429)
        if request.method in {"POST", "PUT", "PATCH"}:
            if request.headers.get("content-type", "").split(";")[0] != "application/json":
                raise Problem("media", "Expected JSON.", 415)
            if request.headers.get("transfer-encoding") or "content-length" not in request.headers:
                raise Problem("length", "A fixed request length is required.", 411)
            if int(request.headers["content-length"]) > MAX_BODY:
                raise Problem("size", "Batch exceeds the request limit. Upload fewer files.", 413)
        request.state.key = key
        async with self.locks[int(key[:4], 16) % len(self.locks)]:
            response = await call_next(request)
        if request.method == "DELETE" and response.status_code < 300:
            response.delete_cookie(
                COOKIE, secure=self.settings.secure_cookie, httponly=True, samesite="strict"
            )
        elif response.status_code < 300 and request.method == "POST":
            response.set_cookie(
                COOKIE,
                token,
                httponly=True,
                secure=self.settings.secure_cookie,
                samesite="strict",
                max_age=self.settings.ttl_hours * 3600,
            )
        return response
