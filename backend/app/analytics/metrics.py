import calendar
import math
import re
from statistics import median
from typing import Literal

import pandas as pd
from pydantic import Field

from app.domain.models import Evidence, Model, Month, Tag


class Query(Model):
    metric: Literal["drained", "energized", "spend", "hours", "entries", "events", "search"]
    month: int | None = Field(ge=1, le=12)
    start: str | None
    end: str | None
    terms: list[str] = Field(max_length=8)
    contains: str = Field(default="", max_length=100)


def number(raw: str | None) -> float | None:
    if not raw:
        return None
    try:
        value = float(re.sub(r"[,$€£₹\s]", "", raw))
        return value if math.isfinite(value) and abs(value) < 1e12 else None
    except ValueError:
        return None


def expense(row: Evidence) -> float | None:
    for field in ("amount", "cost", "spend"):
        value = number(row.metadata.get(field))
        if value is not None:
            return value
    return None


def reported_energy(text: str) -> Literal["low", "high"] | None:
    """Recover unambiguous first-person statements missed during tagging."""
    signals = set(
        re.findall(
            r"(?:^|[.!?\n])\s*(?:i |we )?(?:felt|feel|feeling) (?:very |so |really )?"
            r"(energized|energised|rested|drained|exhausted|tired)\b",
            text.casefold(),
        )
    )
    positive = {"energized", "energised", "rested"}
    if signals and signals <= positive:
        return "high"
    if signals and signals.isdisjoint(positive):
        return "low"
    return None


def period(e: Evidence) -> str:
    return e.timestamp.strftime("%Y-%m") if e.timestamp else "Undated"


def label(key: str) -> str:
    return f"{calendar.month_name[int(key[-2:])]} {key[:4]}" if key != "Undated" else key


def summarize(rows: list[Evidence], tags: dict[str, Tag]) -> list[Month]:
    data = []
    examples: dict[str, list[str]] = {}
    for e in rows:
        key = period(e)
        examples.setdefault(key, []).append(e.id)
        amount = expense(e)
        tag = tags.get(e.content_hash)
        data.append(
            dict(
                month=key,
                entries=1,
                events=int(e.source_type == "ics"),
                hours=number(e.metadata.get("hours")) or 0.0,
                spend=amount or 0.0,
                expenses=int(amount is not None),
                drained=int(tag is not None and tag.energy == "low"),
                energized=int(tag is not None and tag.energy == "high"),
            )
        )
    if not data:
        return []
    totals = pd.DataFrame(data).groupby("month", as_index=False).sum().round(2)
    months = [
        Month.model_validate({**row, "examples": examples[str(row["month"])][:3]})
        for row in totals.to_dict("records")
    ]
    baseline = median(m.entries for m in months)
    previous: Month | None = None
    for m in months:
        if m.month == "Undated":
            continue
        m.unusual_load = m.entries > max(3, baseline * 1.5)
        if previous:
            m.entry_change = m.entries - previous.entries
        previous = m
    return months


def gaps(months: list[Month]) -> list[str]:
    years: dict[str, set[int]] = {}
    for month in months:
        if month.month != "Undated":
            years.setdefault(month.month[:4], set()).add(int(month.month[-2:]))
    result = [] if years else ["No dated entries. Add dates to compare months."]
    for year, present in years.items():
        missing = [calendar.month_name[m] for m in range(1, 13) if m not in present]
        if missing:
            result.append(
                f"No dated evidence in {year} for "
                + ", ".join(missing)
                + ". Gaps do not imply inactivity."
            )
    if not any(m.drained + m.energized for m in months):
        result.append("No clear energy signals. Add notes on how the work felt.")
    if not any(m.expenses for m in months):
        result.append("Spending cannot be assessed without amounts.")
    return result


def pressure(months: list[Month]) -> list[int]:
    dated = [m for m in months if m.month != "Undated"]
    baseline = median(m.hours for m in dated) if dated else 0
    return sorted(
        {int(m.month[-2:]) for m in dated if m.drained >= 2 or m.hours > max(4, baseline * 1.5)}
    )
