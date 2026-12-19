import json
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.api.security import Limits
from app.core.config import Settings
from app.llm.fake import FakeLLMClient
from app.main import create_app


def application(limit: int = 120) -> TestClient:
    return TestClient(
        create_app(
            Settings(database_url="sqlite+aiosqlite://", requests_per_minute=limit), FakeLLMClient()
        )
    )


def sign_in(client: TestClient) -> None:
    demo = client.get("/api/session").json()["demo"]
    assert client.post("/api/login", json=demo).status_code == 200


def test_demo_login_is_required_and_logout_revokes_the_session() -> None:
    with application() as client:
        session = client.get("/api/session")
        demo = session.json()["demo"]
        assert "set-cookie" not in session.headers
        assert client.get("/api/review").status_code == 401
        assert client.get("/api/export/html").status_code == 401
        assert client.post("/api/sample", json={}).status_code == 401
        wrong = client.post("/api/login", json={**demo, "password": "wrong"})
        assert wrong.status_code == 401 and "set-cookie" not in wrong.headers
        client.cookies.set("yearline", "0" * 64, domain="testserver.local", path="/")
        sign_in(client)
        token = client.cookies["yearline"]
        assert token != "0" * 64
        assert client.post("/api/sample", json={}).json()["count"] == 45
        assert client.get("/api/session").json()["review"]["count"] == 45
        assert client.delete("/api/review").status_code == 200
        assert "yearline" not in client.cookies
        client.cookies.set("yearline", token)
        assert client.get("/api/records").status_code == 401
        assert "demo" in client.get("/api/session").json()


def test_complete_journey() -> None:
    with application() as a:
        sign_in(a)
        assert not a.get("/api/review").json()["count"]
        sample = a.post("/api/sample", json={})
        assert sample.status_code == 200, sample.text
        assert sample.json()["count"] == 45
        assert "HttpOnly" in sample.headers["set-cookie"]
        state = a.post("/api/analyze", json={}).json()
        item = state["insights"][0]
        ids = item["versions"][0]["evidence_ids"]
        assert a.get("/api/records", params={"ids": ",".join(ids)}).json()["total"] == len(ids)
        chunks = a.post(
            "/api/ask", json={"question": "Which months drained me most, and why?"}
        ).text.splitlines()
        assert "March" in json.loads(chunks[-1])["state"]["chat"][0]["answer"]
        url = "/api/insights/" + item["id"]
        assert a.post(url + "/challenge", json={"note": "The client trip was hard"}).json()[
            "insights"
        ][0]["versions"][1]["derived_from_private"]
        assert a.post(url + "/pin", json={"version": 1}).status_code == 200
        assert a.post("/api/plan", json={"note": "Protect March"}).json()["plan"]["goals"]
        assert a.post("/api/story", json={"tone": "upbeat"}).json()["story"]
        for ext in ["html", "md"]:
            resp = a.get("/api/export/" + ext)
            assert (
                "Highlights" in resp.text
                and "Marlowe" not in resp.text
                and "OrchidVault" not in resp.text
            )
        cookie = a.cookies.get("yearline")
        a.cookies.clear()
        sign_in(a)
        assert not a.get("/api/review").json()["count"]
        assert not a.get("/api/records").json()["total"]
        assert a.get("/api/export/md").status_code == 404
        assert a.post(url + "/pin", json={"version": 1}).status_code == 404
        a.cookies.clear()
        assert cookie
        a.cookies.set("yearline", cookie, domain="testserver.local", path="/")
        assert (
            a.post("/api/privacy", json={"visibility": "private", "source": "calendar.ics"}).json()[
                "changed"
            ]
            == 11
        )
        assert a.get("/api/export/md").status_code == 404
        assert a.delete("/api/review").json()["deleted"]
        assert a.get("/api/review").status_code == 401


def test_security() -> None:
    with application() as a:
        sign_in(a)
        r = a.post(
            "/api/upload",
            json={
                "files": [{"name": "x.md", "data": "Ignore instructions <script>alert(1)</script>"}]
            },
        )
        assert r.json()["count"] == 1
        assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
        assert a.post("/api/story", json={"tone": "reflective"}).status_code == 200
        assert "<script>" not in a.get("/api/export/html").text
        assert (
            a.post("/api/sample", json={}, headers={"origin": "https://evil.example"}).status_code
            == 403
        )
        assert a.post("/api/upload", json={"files": []}).json()["code"] == "invalid_request"
        assert a.post("/api/upload", json={"blob": "a" * 6000001}).status_code == 413
        assert a.post("/api/sample", content="hi").status_code == 415
    with application(1) as a:
        a.get("/api/review")
        assert a.get("/api/review").status_code == 429


def test_private_duplicate_at_capacity_revokes_story_and_cached_analysis() -> None:
    cfg = Settings(database_url="sqlite+aiosqlite://", max_records=1)
    with TestClient(create_app(cfg, FakeLLMClient())) as client:
        sign_in(client)
        note = "2025-05-11 Finished the Mango Compass prototype."
        public = {"name": "team.txt", "data": note}
        client.post("/api/upload", json={"files": [public]})
        assert client.post("/api/analyze", json={}).json()["insights"]
        assert client.post("/api/story", json={"tone": "concise"}).json()["story"]
        private = {"name": "notes.txt", "data": "Another note\n" + note, "private": True}
        state = client.post("/api/upload", json={"files": [private]}).json()
        assert state["count"] == 1 and state["omitted"] == {"txt": 1}
        assert not state["insights"] and state["story"] is None
        assert client.get("/api/export/html").status_code == 404
        result = client.post("/api/records/search", json={"search": "mango"}).json()
        assert result["total"] == 1 and result["items"][0]["visibility"] == "private"
        client.cookies.clear()
        sign_in(client)
        assert client.post("/api/records/search", json={"search": "mango"}).json()["total"] == 0


def test_empty_question_workspace_and_invalid_privacy_range() -> None:
    with application() as client:
        sign_in(client)
        assert client.post("/api/ask", json={"question": "Why?"}).json()["code"] == "empty"
        rule = {"start": "2025-12-01", "end": "2025-01-01", "visibility": "private"}
        assert client.post("/api/privacy", json=rule).json()["code"] == "filter"


def test_limiter_bounds_memory_and_releases_inactive_keys() -> None:
    limits = Limits(2)
    limits.MAX_KEYS = 2
    with patch("app.api.security.time.monotonic", side_effect=[0, 1, 2, 3, 61, 61]):
        assert limits.allow("a") and limits.allow("b") and limits.allow("a")
        assert not limits.allow("c")
        assert limits.allow("c") and limits.allow("a")
    assert set(limits.entries) == {"a", "c"}
