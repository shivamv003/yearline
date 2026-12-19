from app.core.config import Problem
from app.domain.models import Finding, Insight
from app.llm.client import LLMClient
from app.llm.schemas import Context, Revision
from app.retrieval.search import pack
from app.services.analysis import selected
from app.services.grounding import version
from app.storage.repository import Workspace


def find(ws: Workspace, key: str) -> Insight:
    item = next((i for i in ws.review.insights if i.id == key), None)
    if item is None:
        raise Problem("missing", "This insight is no longer available.", 404)
    return item


def pin(ws: Workspace, key: str, index: int | None) -> None:
    item = find(ws, key)
    if index is not None and not 1 <= index <= len(item.versions):
        raise Problem("version", "Unknown version.")
    item.pinned = index
    ws.review.story = None
    ws.review.plan = None


async def challenge(ws: Workspace, client: LLMClient, key: str, note: str, private: bool) -> None:
    item = find(ws, key)
    if len(item.versions) >= 50:
        raise Problem("versions", "The 50-version limit for this insight has been reached.")
    old = item.selected
    personal = old.derived_from_private or private
    rows = sorted(
        (r for r in ws.rows if personal or r.visibility == "public"),
        key=lambda r: r.id not in old.evidence_ids,
    )
    context = Context(
        note=note,
        insights=[i for i in selected(ws) if i.id == key],
        records=pack(rows, ws.review.tags),
    )
    result = await client.generate(Revision, context)
    finding = result.finding
    if result.decision != "revised":
        finding = Finding.model_validate(context.insights[0].model_dump(exclude={"id"}))
    allowed = {r.id for r in context.records}
    v = version(finding, [r for r in rows if r.id in allowed], len(item.versions) + 1, personal)
    v.user_context = note
    v.decision = result.decision
    v.reasoning = result.reasoning
    item.versions.append(v)
    if not item.pinned:
        ws.review.story = None
        ws.review.plan = None
