import pytest

from app.ingestion.parse import Upload, ingest, safe_cell, samples


def test_mixed() -> None:
    files = [
        Upload(name="../x.csv", data="date,note\n01/21/2025,Hello\n,hi\n,,bad"),
        Upload(name="x.json", data='[{},{"note":"[private] hi"}]'),
        Upload(name="file.txt", data=""),
    ]
    rows, reports = ingest(files, [], 30)
    assert [r.skipped for r in reports] == [1, 1, 1]
    assert rows[0].timestamp and rows[0].timestamp.day == 21 and rows[0].source == "x.csv"
    assert rows[1].timestamp is None and rows[2].visibility == "private"
    assert len(ingest(files, rows, 30)[0]) == 3


def test_sample() -> None:
    rows, reports = ingest(samples(), [], 100)
    assert all(r.accepted and not r.skipped for r in reports)
    assert sum(r.visibility == "private" for r in rows) == 2
    assert all(r.timestamp for r in rows)


@pytest.mark.parametrize(
    "name,body",
    [
        ("a.txt", "PK\x03\x04"),
        ("a.csv", "x"),
        ("a.exe", "abc"),
        ("a.ics", "x"),
        ("a.json", "{"),
        ("a.md", "x" * 1000001),
    ],
)
def test_bad(name: str, body: str) -> None:
    assert ingest([Upload(name=name, data=body)], [], 3)[1][0].skipped


def test_cells() -> None:
    for prefix in (" =", "-", "+", "@"):
        assert safe_cell(prefix + "DDE").startswith("'")
    assert safe_cell("ok") == "ok"


def test_visibility_survives_whitespace_and_case() -> None:
    csv = Upload(name="a.csv", data="date,visibility,note\n2025-02-01, Private ,Hello")
    assert ingest([csv], [], 10)[0][0].visibility == "private"
