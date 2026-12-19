from app.analytics.metrics import Query, gaps, pressure, summarize
from app.ingestion.parse import ingest, samples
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
