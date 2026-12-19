import html
import re
import unicodedata
from collections import Counter
from datetime import date

from pydantic import Field

from app.core.config import Problem
from app.domain.models import Evidence, Model, Story, Visibility
from app.storage.repository import Workspace


class Rule(Model):
    visibility: Visibility
    id: str | None = Field(default=None, max_length=32)
    source: str | None = Field(default=None, max_length=120)
    keyword: str | None = Field(default=None, max_length=100)
    start: date | None = None
    end: date | None = None


def apply(ws: Workspace, rule: Rule) -> int:
    word = (rule.keyword or "").strip().casefold()
    if rule.start and rule.end and rule.start > rule.end:
        raise Problem("filter", "The start date must be on or before the end date.")
    if not any([word, rule.id, rule.source, rule.start, rule.end]):
        raise Problem("filter", "Choose a record, source, keyword or date range.")
    count = 0
    for r in ws.rows:
        if rule.id and r.id != rule.id or rule.source and rule.source != r.source:
            continue
        tag = ws.review.tags.get(r.content_hash)
        if word and word not in (r.text + " " + (tag.theme if tag else "")).casefold():
            continue
        if (rule.start or rule.end) and (
            not r.timestamp
            or not (rule.start or date.min) <= r.timestamp.date() <= (rule.end or date.max)
        ):
            continue
        if r.visibility != rule.visibility:
            r.visibility = rule.visibility
            count += 1
    if count:
        ws.review.changed(new_data=True)
        ws.review.tags.clear()
    return count


def public_view(rows: list[Evidence]) -> list[Evidence]:
    return [r for r in rows if r.visibility == "public"]


def omissions(rows: list[Evidence]) -> dict[str, int]:
    return dict(Counter(r.source_type for r in rows if r.visibility == "private"))


def tokens(text: str) -> list[str]:
    return re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold().replace("_", " "))


def numbers(text: str) -> set[str]:
    return {
        n for n in re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")) if len(n) >= 3 or "." in n
    }


def leaks(story: Story, private: list[str]) -> bool:
    return overlaps(" ".join(story.model_dump().values()), private)


def overlaps(text: str, private: list[str]) -> bool:
    words = tokens(html.unescape(text))
    amounts = numbers(text)
    vocabulary = set(words)
    phrases = {
        n: {" ".join(words[i : i + n]) for i in range(len(words) - n + 1)} for n in range(1, 5)
    }
    for source in private:
        items = tokens(source)
        if not items:
            continue
        width = min(len(items), 4)
        if any(
            " ".join(items[i : i + width]) in phrases[width] for i in range(len(items) - width + 1)
        ):
            return True
        if amounts & numbers(source) or any(
            value in vocabulary
            for value in re.findall(r"(?:amount\s*:\s*|[$€₹£])([0-9]+)\b", source, re.I)
        ):
            return True
        names = re.findall(r"\b[A-Z][\w-]{3,}\b", source)
        distinctive = {
            w.casefold()
            for w in names
            if w
            not in {
                "The",
                "This",
                "That",
                "Private",
                "After",
                "Before",
                "With",
                "From",
                "Started",
                "Felt",
            }
        }
        distinctive.update(
            w for w in items if len(w) >= 12 or (any(x.isdigit() for x in w) and len(w) > 4)
        )
        if vocabulary & distinctive:
            return True
    return False
