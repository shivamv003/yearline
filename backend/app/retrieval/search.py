import re
from itertools import islice, zip_longest

from app.analytics.metrics import Query, period
from app.domain.models import Evidence, Model, Tag


class Snippet(Model):
    id: str
    month: str
    source_type: str = ""
    date: str = ""
    text: str
    energy: str = ""
    theme: str = ""
    notable: bool = False


CONTEXT_BYTES = 16000
MAX_SNIPPETS = 60


def select(rows: list[Evidence], query: Query) -> list[Evidence]:
    def matches(e: Evidence) -> bool:
        if query.contains and query.contains.casefold() not in e.text.casefold():
            return False
        if query.month and (not e.timestamp or e.timestamp.month != query.month):
            return False
        if query.start or query.end:
            if not e.timestamp or not (query.start or "") <= e.timestamp.date().isoformat() <= (
                query.end or "9999"
            ):
                return False
        return True

    terms = {w.casefold() for w in query.terms if len(w) >= 3}

    def score(e: Evidence) -> int:
        return len(terms.intersection(re.findall(r"\w+", e.text.casefold())))

    result = [e for e in rows if matches(e)]
    return sorted(result, key=score, reverse=True) if terms else result


def pack(rows: list[Evidence], tags: dict[str, Tag], *, balanced: bool = False) -> list[Snippet]:
    if balanced:
        groups: dict[str, list[Evidence]] = {}
        for e in rows:
            groups.setdefault(period(e), []).append(e)
        # Stop after the prompt window even when the import spans many years.
        rounds = zip_longest(*groups.values())
        rows = list(islice((r for batch in rounds for r in batch if r is not None), MAX_SNIPPETS))
    budget = CONTEXT_BYTES
    result = []
    for e in rows[:MAX_SNIPPETS]:
        tag = tags.get(e.content_hash)
        item = Snippet(
            id=e.id,
            source_type=e.source_type,
            month=period(e),
            date=e.timestamp.date().isoformat() if e.timestamp else "",
            text=e.text[:500],
            energy=tag.energy if tag else "",
            theme=tag.theme[:64] if tag else "",
            notable=bool(tag and tag.notable),
        )
        budget -= len(item.model_dump_json().encode())
        if budget < 0:
            break
        result.append(item)
    return result
