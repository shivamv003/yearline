import asyncio

from app.analytics.metrics import Query, expense, label, number, period, summarize
from app.core.config import Problem
from app.domain.models import Answer, Evidence, Response
from app.llm.client import LLMClient
from app.llm.schemas import Context
from app.retrieval.search import pack, select
from app.services.analysis import enrich
from app.services.grounding import validate
from app.storage.repository import Workspace


def metrics(ws: Workspace, q: Query, rows: list[Evidence]) -> tuple[str, list[Evidence]]:
    state = ws.review
    if q.metric == "search":
        return "", rows
    months = state.months if len(rows) == len(ws.rows) else summarize(rows, state.tags)

    def matches(r: Evidence) -> bool:
        if q.metric in ("drained", "energized"):
            tag = state.tags.get(r.content_hash)
            return bool(tag and tag.energy == ("low" if q.metric == "drained" else "high"))
        if q.metric == "hours":
            return number(r.metadata.get("hours")) is not None
        if q.metric == "events":
            return r.source_type == "ics"
        if q.metric == "spend":
            return expense(r) is not None
        return True

    candidates = [r for r in rows if matches(r)]
    keys = {period(r) for r in candidates}
    ranked = sorted(
        (m for m in months if m.month in keys), key=lambda m: getattr(m, q.metric), reverse=True
    )
    if not ranked:
        return "", []
    total = round(sum(getattr(m, q.metric) for m in ranked), 2)
    top = ranked[:3]
    name = {
        "drained": "Low-energy mentions",
        "energized": "High-energy mentions",
        "spend": "Recorded spending",
        "hours": "Recorded hours",
        "entries": "Entries",
        "events": "Calendar events",
    }[q.metric]
    result = (
        f"{name} · {total:,} total. "
        + ", ".join(f"{label(m.month)} ({getattr(m, q.metric):,})" for m in top)
        + "."
    )
    examples = [next(r for r in candidates if period(r) == m.month) for m in top]
    shown = {r.id for r in examples}
    return result, examples + [r for r in candidates if r.id not in shown]


async def ask(ws: Workspace, client: LLMClient, question: str) -> Answer:
    state = ws.review
    if not ws.rows:
        raise Problem("empty", "Add some sources first.")
    if not state.months:
        await enrich(ws, client)
    c = Context(
        question=question, history=[t for a in state.chat[-4:] for t in (a.question, a.answer)]
    )
    q = await client.generate(Query, c)
    c.tool_result, rows = await asyncio.to_thread(metrics, ws, q, select(ws.rows, q))
    c.records = pack(rows, state.tags)
    allowed = {r.id for r in c.records}
    try:
        if not c.records:
            raise Problem("unsupported", "No matches")
        response = await client.generate(Response, c)
        validated = validate(response, [r for r in rows if r.id in allowed])
        item = Answer(
            **validated.model_dump(),
            question=question,
            calculation=c.tool_result,
            derived_from_private=any(r.visibility == "private" for r in ws.rows),
        )
    except Problem as exc:
        if exc.code != "unsupported":
            raise
        item = Answer(
            question=question,
            answer="The data doesn't show this. Add dated notes, calendar events or amounts directly related to your question.",
            confidence="low",
            caveats=["Thin evidence — no verifiable supporting records."],
            evidence_ids=[],
            derived_from_private=False,
        )
    state.chat = (state.chat + [item])[-100:]
    return item
