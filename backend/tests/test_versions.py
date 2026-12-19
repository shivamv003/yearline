import pytest

from app.core.config import Problem
from app.llm.fake import FakeLLMClient
from app.services.analysis import analyze
from app.services.challenge import challenge, pin
from app.services.planner import plan
from tests.test_analysis import sample


async def test_history() -> None:
    ws = sample()
    client = FakeLLMClient()
    await analyze(ws, client)
    item = ws.review.insights[0]
    for note, decision in [
        ("I never felt drained", "defended"),
        ("Why?", "needs_more_evidence"),
        ("It was because of travel", "revised"),
    ]:
        await challenge(ws, client, item.id, note, False)
        assert item.selected.decision == decision
    assert len(item.versions) == 4
    pin(ws, item.id, 1)
    assert item.selected.version == 1
    with pytest.raises(Problem):
        pin(ws, item.id, 9)
    await plan(ws, client, "Fewer goals, protect March")
    p = ws.review.plan
    assert p and len(p.goals) == 1
    assert p.goals[0].evidence_ids == item.selected.evidence_ids
    assert all(m.month not in [3, 9] for m in p.goals[0].milestones)
