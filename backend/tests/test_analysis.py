from app.domain.models import Review
from app.ingestion.parse import ingest, samples
from app.llm.fake import FakeLLMClient
from app.services.analysis import analyze
from app.storage.repository import Workspace


def sample() -> Workspace:
    return Workspace("sample", 0, Review(), ingest(samples(), [], 100)[0])


async def test_golden() -> None:
    ws = sample()
    await analyze(ws, FakeLLMClient())
    assert {i.selected.type for i in ws.review.insights} == {
        "pattern",
        "turning_point",
        "blind_spot",
    }
    assert all(set(i.selected.evidence_ids) <= {r.id for r in ws.rows} for i in ws.review.insights)
    assert len(ws.review.tags) == len(ws.rows)
    assert ws.review.months[2].drained == 3
    assert any(i.selected.confidence == "low" for i in ws.review.insights)
    assert "July" in ws.review.gaps[0]
