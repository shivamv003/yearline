import pytest

from app.core.config import Problem
from app.domain.models import Response
from app.ingestion.parse import ingest, samples
from app.services.grounding import validate


def test_confidence() -> None:
    rows, _ = ingest(samples(), [], 200)
    for ids in [[], ["unknown"], [rows[0].id, "unknown"]]:
        with pytest.raises(Problem):
            validate(Response(answer="x", confidence="high", evidence_ids=ids, caveats=[]), rows)
    r = validate(
        Response(answer="x", confidence="high", evidence_ids=[rows[0].id] * 4, caveats=[]), rows
    )
    assert r.confidence == "low" and "Thin evidence" in r.caveats[0]
