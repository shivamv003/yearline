from app.domain.models import Model, Review
from app.ingestion.parse import Upload, ingest, samples
from app.llm.fake import FakeLLMClient
from app.llm.schemas import Context, Findings, Labels
from app.services.analysis import analyze
from app.services.qa import ask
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


class NeutralTagger(FakeLLMClient):
    async def generate[T: Model](self, schema: type[T], context: Context) -> T:
        output = await super().generate(schema, context)
        if isinstance(output, Labels):
            for tag in output.labels:
                tag.energy = "neutral"
        if isinstance(output, Findings):
            output.insights = [i for i in output.insights if i.type != "blind_spot"]
        return output


async def test_one_note_consistent_across_metrics_insights_and_qa() -> None:
    note = "2025-05-14 Started walking. I felt energized after the first walk."
    rows, _ = ingest([Upload(name="journal.txt", data=note)], [], 10)
    ws = Workspace("personal", 0, Review(), rows)
    client = NeutralTagger()
    await analyze(ws, client)
    assert ws.review.months[0].energized == 1
    assert any(i.selected.type == "pattern" for i in ws.review.insights)
    assert any("blind spot" in gap for gap in ws.review.gaps)
    response = await ask(ws, client, "Which month was I energized by walking?")
    assert "May 2025 (1)" in response.calculation
    assert response.confidence == "low" and response.evidence_ids == [rows[0].id]
