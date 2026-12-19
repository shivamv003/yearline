import asyncio
import secrets
from itertools import batched

from app.analytics.metrics import gaps, summarize
from app.core.config import Problem
from app.domain.models import Evidence, Insight, Tag
from app.llm.client import LLMClient
from app.llm.schemas import Context, Findings, Labels, Selected
from app.retrieval.search import pack
from app.services.grounding import version
from app.storage.repository import Workspace

BATCH = 20
CONCURRENCY = 3


def selected(ws: Workspace, public: bool = False) -> list[Selected]:
    return [
        Selected.model_validate(
            {
                "id": insight.id,
                **insight.selected.model_dump(
                    include={"claim", "type", "time_span", "confidence", "caveats", "evidence_ids"}
                ),
            }
        )
        for insight in ws.review.insights
        if not public or not insight.selected.derived_from_private
    ]


async def enrich(ws: Workspace, client: LLMClient) -> None:
    state = ws.review
    missing = [r for r in ws.rows if r.content_hash not in state.tags]

    async def batch(items: tuple[Evidence, ...]) -> None:
        snippets = pack(list(items), {})
        if len(snippets) < len(items):
            await batch(items[: len(snippets)])
            await batch(items[len(snippets) :])
            return
        labels = await client.generate(Labels, Context(records=snippets))
        mapped = {
            tag.id: Tag.model_validate(tag.model_dump(exclude={"id"})) for tag in labels.labels
        }
        for e in items:
            if e.id in mapped:
                state.tags[e.content_hash] = mapped[e.id]

    groups = (
        batch_rows
        for visibility in ("public", "private")
        for batch_rows in batched((r for r in missing if r.visibility == visibility), BATCH)
    )
    for wave in batched(groups, CONCURRENCY):
        results = await asyncio.gather(*(batch(items) for items in wave), return_exceptions=True)
        failure = next((r for r in results if isinstance(r, BaseException)), None)
        if failure:
            if not isinstance(failure, Problem):
                raise failure
            break
    if len(state.tags) < len(ws.rows):
        state.notices.append("Some entries could not be tagged. Energy signals may be incomplete.")
    if missing or not state.months:
        state.months = await asyncio.to_thread(summarize, ws.rows, state.tags)
    state.gaps = gaps(state.months)


async def analyze(ws: Workspace, client: LLMClient) -> None:
    state = ws.review
    if not ws.rows:
        raise Problem("empty", "Add some sources first.")
    if state.insights:
        return
    await enrich(ws, client)
    public = [e for e in ws.rows if e.visibility == "public"]
    # Independent synthesis prevents uncited private context entering public claims.
    for rows, personal in [(public, False), (ws.rows, True)]:
        if not rows or (personal and len(public) == len(ws.rows)):
            continue
        months = (
            state.months
            if len(rows) == len(ws.rows)
            else await asyncio.to_thread(summarize, rows, state.tags)
        )
        snippets = pack(rows, state.tags, balanced=True)
        allowed = {s.id for s in snippets}
        subset = [r for r in rows if r.id in allowed]
        try:
            output = await client.generate(Findings, Context(records=snippets, monthly=months[:36]))
        except Problem:
            if not state.insights:
                raise
            state.notices.append(
                "Only public insights were available. Personal analysis could not finish."
            )
            break
        for finding in output.insights:
            if personal and not any(
                r.visibility == "private" and r.id in finding.evidence_ids for r in subset
            ):
                continue
            try:
                v = version(finding, subset, 1, personal)
            except Problem:
                state.notices.append(
                    "A finding was omitted because its sources could not be verified."
                )
                continue
            state.insights.append(Insight(id=secrets.token_hex(6), versions=[v]))
    if not state.insights:
        state.gaps.append("No supported findings yet. Add dated examples or a retrospective.")
