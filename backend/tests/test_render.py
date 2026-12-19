from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Problem, Settings
from app.llm.client import Gemini
from app.llm.fake import FakeLLMClient
from app.main import create_app


def test_render_origin_and_health() -> None:
    origin = "https://yearline-test.onrender.com"
    cfg = Settings(
        database_url="sqlite+aiosqlite://", render_external_url=origin, llm_mode="gemini"
    )
    with TestClient(create_app(cfg, FakeLLMClient()), base_url=origin) as client:
        health = client.get("/healthz")
        assert health.json() == {"status": "ok", "mode": "gemini"}
        assert "set-cookie" not in health.headers
        access = client.get("/api/session").json()
        assert access["mode"] == "gemini"
        login = client.post("/api/login", json=access["demo"], headers={"origin": origin})
        assert "Secure" in login.headers["set-cookie"]
        assert "HttpOnly" in login.headers["set-cookie"]
        loaded = client.post("/api/sample", json={}, headers={"origin": origin})
        assert loaded.status_code == 200
        assert "Secure" in loaded.headers["set-cookie"]
        assert client.get("/api/review").json()["count"] == 45
        for untrusted in ("https://other.onrender.com", "http://localhost:8000"):
            assert (
                client.post("/api/sample", json={}, headers={"origin": untrusted}).status_code
                == 403
            )


async def test_shared_gemini_limit() -> None:
    provider = Gemini(Settings(gemini_api_key=SecretStr("test"), gemini_hourly_call_limit=1))
    try:
        with patch("app.llm.client.time.monotonic", side_effect=[0, 3599, 3600]):
            provider.reserve_call()
            with pytest.raises(Problem, match="shared Gemini"):
                provider.reserve_call()
            provider.reserve_call()
    finally:
        await provider.client.aclose()
