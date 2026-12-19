import pytest
from fastapi.testclient import TestClient

from app.core.config import Problem, Settings
from app.domain.models import Model
from app.llm.fake import FakeLLMClient
from app.llm.schemas import Context, Findings, Labels, Proposal
from app.main import create_app
from app.services.analysis import analyze
from app.services.planner import plan
from tests.test_analysis import sample


class Unreliable(FakeLLMClient):
    async def generate[T: Model](self, schema: type[T], context: Context) -> T:
        if schema is Labels:
            raise Problem("model_unavailable", "Provider unavailable", 503)
        output = await super().generate(schema, context)
        if isinstance(output, Findings):
            output.insights.append(
                output.insights[0].model_copy(update={"evidence_ids": ["missing"]})
            )
        if isinstance(output, Proposal):
            output.goals[0].insight_ids = ["missing"]
        return output


async def test_partial_results() -> None:
    ws = sample()
    await analyze(ws, Unreliable())
    assert not ws.review.tags and ws.review.months
    assert "Some entries" in ws.review.notices[0]
    assert ws.review.insights and all(
        "missing" not in item.selected.evidence_ids for item in ws.review.insights
    )
    with pytest.raises(Problem, match="valid links"):
        await plan(ws, Unreliable(), "")
    assert ws.review.plan is None
    with pytest.raises(Problem, match="one month free"):
        await plan(ws, FakeLLMClient(), "protect January February March")


def test_budget_preserves_sources() -> None:
    cfg = Settings(database_url="sqlite+aiosqlite://", llm_mode="gemini", token_budget=1)
    with TestClient(create_app(cfg, FakeLLMClient())) as c:
        assert c.post("/api/login", json=c.get("/api/session").json()["demo"]).status_code == 200
        assert c.post("/api/sample", json={}).status_code == 200
        assert c.post("/api/analyze", json={}).status_code == 429
        assert c.get("/api/records").json()["total"] == 45
        assert c.delete("/api/review").status_code == 200
