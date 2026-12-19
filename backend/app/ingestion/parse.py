import base64
import csv
import hashlib
import io
import json
import re
import secrets
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dateutil.parser import parse
from pydantic import Field

from app.domain.models import Evidence, Model

FILE_LIMIT = 1_000_000
ROW_LIMIT = 2000
MAX_TEXT = 4000
FORMATS = {"csv", "txt", "md", "json", "ics"}
DATE_KEYS = ("timestamp", "date", "start", "datetime", "time", "created_at")
PRIVATE = {"true", "yes", "1", "private"}


class Upload(Model):
    name: str = Field(min_length=1, max_length=255)
    data: str = Field(max_length=1_500_000)
    encoded: bool = False
    private: bool = False


class Report(Model):
    source: str
    accepted: int = 0
    skipped: int = 0
    reasons: dict[str, int] = {}

    def skip(self, why: str) -> None:
        self.skipped += 1
        self.reasons[why] = self.reasons.get(why, 0) + 1


def timestamp(value: str) -> datetime | None:
    if not value or len(value) > 80 or not re.search(r"\d{4}", value):
        return None
    try:
        dt = parse(value, default=datetime(2000, 1, 1))
        return dt.replace(tzinfo=dt.tzinfo or UTC).astimezone(UTC)
    except (ValueError, OverflowError):
        return None


def decode(file: Upload) -> str:
    raw = base64.b64decode(file.data, validate=True) if file.encoded else file.data.encode()
    if len(raw) > FILE_LIMIT:
        raise ValueError("size")
    if raw.startswith((b"PK\x03\x04", b"\x1f\x8b", b"%PDF", b"MZ", b"\x89PNG")):
        raise ValueError("binary")
    try:
        body = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
    except UnicodeDecodeError:
        body = raw.decode("cp1252", errors="replace")
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", body) or re.match(
        r"\s*<(?:!doctype|html|\?xml)", body, re.I
    ):
        raise ValueError("binary")
    return body.strip()


def calendar_date(lines: str, key: str, raw: str) -> str:
    zone = re.search(rf"^{key};[^:\n]*TZID=([^;:\r\n]+)", lines, re.M | re.I)
    dt = timestamp(raw)
    if not dt or not zone or raw.endswith("Z"):
        return raw
    try:
        local = ZoneInfo(zone[1].strip('"'))
    except (ZoneInfoNotFoundError, ValueError):
        return ""
    return dt.replace(tzinfo=local).astimezone(UTC).isoformat()


def calendar_rows(body: str) -> Iterator[dict[str, str]]:
    if not body.upper().startswith("BEGIN:VCALENDAR"):
        raise ValueError("calendar")
    for event in re.split(r"BEGIN:VEVENT", re.sub(r"\r?\n[ \t]", "", body), flags=re.I)[1:]:
        lines, separator, _ = event.partition("END:VEVENT")
        props = {
            line.partition(":")[0].split(";")[0].upper(): line.partition(":")[2]
            for line in lines.splitlines()
        }
        if not separator or not props.get("SUMMARY"):
            yield {}
            continue
        start = calendar_date(lines, "DTSTART", props.get("DTSTART", ""))
        item = {
            "text": props["SUMMARY"] + " " + props.get("DESCRIPTION", ""),
            "date": start,
            "visibility": "private"
            if props.get("CLASS", "").strip().upper() in {"PRIVATE", "CONFIDENTIAL"}
            else "public",
        }
        a, b = timestamp(start), timestamp(calendar_date(lines, "DTEND", props.get("DTEND", "")))
        if a and b and b > a:
            item["hours"] = str((b - a).total_seconds() / 3600)
        yield item


def rows(body: str, ext: str) -> Iterator[dict[str, str]]:
    if ext == "ics":
        yield from calendar_rows(body)
    elif ext == "csv":
        delimiter = max(",;\t", key=body.splitlines()[0].count)
        if delimiter not in body.splitlines()[0]:
            raise ValueError("csv")
        reader = csv.DictReader(io.StringIO(body), delimiter=delimiter, strict=True)
        for row in reader:
            if None in row or len(row) > 64:
                yield {}
            else:
                yield {k.strip().lower(): (v or "").strip() for k, v in row.items()}
    elif ext == "json":
        parsed = json.loads(body)
        if isinstance(parsed, dict):
            parsed = next(
                (
                    parsed[k]
                    for k in ("records", "events", "entries", "items")
                    if isinstance(parsed.get(k), list)
                ),
                [parsed],
            )
        if not isinstance(parsed, list):
            raise ValueError("json")
        for obj in parsed:
            if isinstance(obj, str):
                yield {"text": obj}
            elif isinstance(obj, dict) and len(obj) <= 64:
                yield {k.lower().strip(): str(v).strip() for k, v in obj.items() if v is not None}
            else:
                yield {}
    else:
        for line in body.splitlines():
            if line.strip():
                match = re.match(
                    r"^[\s#*\[-]*(\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}(?:T[\d:+Z-]+)?)[\]\s:|–-]+(.+)",
                    line,
                )
                yield {"date": match[1], "text": match[2]} if match else {"text": line.strip()}


def normalize(row: dict[str, str], source: str, ext: str, private: bool) -> Evidence | None:
    date_value = next((row[k] for k in DATE_KEYS if row.get(k)), "")
    hidden = private or any(
        row.get(k, "").strip().lower() in PRIVATE for k in ("visibility", "private", "is_private")
    )
    data = {
        k: v
        for k, v in row.items()
        if v and k not in (*DATE_KEYS, "visibility", "private", "is_private")
    }
    text = " · ".join(
        v if k in ("text", "description", "note", "title", "summary") else f"{k}: {v}"
        for k, v in data.items()
    )
    if not text.strip() or len(text) > MAX_TEXT:
        return None
    hidden = hidden or bool(re.search(r"\[private\]|#private\b", text, re.I))
    digest = hashlib.sha256(json.dumps([ext, date_value, text]).encode()).hexdigest()
    return Evidence(
        id=secrets.token_hex(8),
        source=source,
        source_type=ext,
        timestamp=timestamp(date_value),
        text=text.strip(),
        visibility="private" if hidden else "public",
        metadata=data,
        content_hash=digest,
    )


def ingest(
    files: list[Upload], existing: list[Evidence], limit: int
) -> tuple[list[Evidence], list[Report]]:
    known = {r.content_hash: r for r in existing}
    reports = []
    for file in files:
        name = re.sub(r"[^\w .()-]", "_", re.split(r"[\\/]", file.name)[-1])[-100:]
        ext = Path(name).suffix[1:].lower()
        report = Report(source=name)
        reports.append(report)
        if ext not in FORMATS:
            report.skip("Unsupported extension")
            continue
        try:
            body = decode(file)
            if body:
                for index, row in enumerate(rows(body, ext)):
                    if index >= ROW_LIMIT:
                        report.skip("Record limit reached, remaining rows omitted")
                        break
                    e = normalize(row, name, ext, file.private)
                    if not e:
                        report.skip("Missing content or invalid row (max 4,000 characters)")
                    elif e.content_hash in known:
                        if e.visibility == "private":
                            known[e.content_hash].visibility = "private"
                        report.skip("Duplicate")
                    elif len(known) >= limit:
                        # Later duplicates may still tighten visibility at capacity.
                        report.skip("Record limit reached")
                    else:
                        known[e.content_hash] = e
                        report.accepted += 1
            if not report.accepted and not report.skipped:
                report.skip("No usable entries")
        except (ValueError, csv.Error, RecursionError, OverflowError):
            report.skip("Malformed, binary or over 1 MB")
    return list(known.values()), reports


def safe_cell(value: str) -> str:
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def samples() -> list[Upload]:
    folder = Path(__file__).resolve().parents[3] / "sample_data"
    return [
        Upload(name=f.name, data=f.read_text(encoding="utf-8"))
        for f in sorted(folder.iterdir())
        if f.suffix[1:] in FORMATS
    ]
