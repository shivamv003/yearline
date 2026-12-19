from app.analytics.metrics import Query, gaps, pressure, reported_energy, summarize
from app.ingestion.parse import Upload, ingest, samples
from app.retrieval.search import pack, select


def test_metrics() -> None:
    rows, _ = ingest(samples(), [], 100)
    months = summarize(rows, {})
    march = months[2]
    assert (march.hours, march.spend, march.events) == (14, 458, 4)
    assert pressure(months) == [3, 9]
    assert "July" in gaps(months)[0]
    subset = select(rows, Query(metric="search", month=3, start=None, end=None, terms=["drained"]))
    assert len(subset) == march.entries and "Drained" in subset[0].text
    assert len(pack(rows * 100, {}, balanced=True)) <= 60


def test_distinct_years_keep_their_own_evidence_gaps() -> None:
    notes = Upload(name="log.txt", data="2024-01-01 First year\n2025-02-01 Next year")
    rows, _ = ingest([notes], [], 10)
    first, second, *_ = gaps(summarize(rows, {}))
    assert "2024" in first and "February" in first and "January" not in first
    assert "2025" in second and "January" in second and "February" not in second


def test_only_clear_energy_statements_can_override_neutral() -> None:
    assert reported_energy("I felt exhausted after the trip.") == "low"
    assert reported_energy("We felt energised on Monday.") == "high"
    assert reported_energy("I never felt tired.") is None
    assert reported_energy("The client felt drained.") is None
    assert reported_energy("I felt tired. I felt rested later.") is None
