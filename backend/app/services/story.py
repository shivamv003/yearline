import asyncio
import html
import re

from app.core.config import Problem
from app.domain.models import Story, Tone
from app.llm.client import LLMClient
from app.llm.schemas import Context
from app.privacy.rules import leaks, overlaps, public_view
from app.retrieval.search import pack
from app.services.analysis import selected
from app.storage.repository import Workspace


def exclude_overlaps(c: Context, private: list[str]) -> None:
    c.records = [r for r in c.records if not overlaps(r.text, private)]
    c.insights = [s for s in c.insights if not overlaps(s.claim, private)]


async def write_story(ws: Workspace, client: LLMClient, tone: Tone) -> None:
    rows = public_view(ws.rows)
    if not rows:
        raise Problem("private_only", "No public entries are available for a story.")
    public_ids = {r.id for r in rows}
    approved = [s for s in selected(ws, public=True) if set(s.evidence_ids) <= public_ids]
    # Story generation only receives public excerpts and approved claims.
    c = Context(records=pack(rows, {}, balanced=True), insights=approved, tone=tone)
    private = [r.text for r in ws.rows if r.visibility == "private"]
    private.extend(
        v.user_context
        for item in ws.review.insights
        for v in item.versions
        if v.derived_from_private and v.user_context
    )
    for retry in (False, True):
        c.retry = retry
        if retry:
            # Remove public inputs that also contain sensitive terms, without sending a denylist.
            await asyncio.to_thread(exclude_overlaps, c, private)
            if not c.records:
                break
        draft = await client.generate(Story, c)
        if not await asyncio.to_thread(leaks, draft, private):
            ws.review.story = draft
            ws.review.tone = tone
            return
    raise Problem(
        "privacy_block",
        "The story still overlapped private details during generation. Export is blocked. Review privacy settings or try another tone.",
        409,
    )


def export(story: Story, as_html: bool) -> str:
    sections = [
        ("Highlights", story.highlights),
        ("Turning points", story.turning_points),
        ("Growth", story.growth),
        ("Looking ahead", story.looking_ahead),
    ]
    if as_html:
        title = html.escape(story.title)
        return (
            '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{title}</title><style>body{{max-width:42rem;margin:8vh auto;padding:2rem;font:1.25rem/1.65 Georgia;color:#28233c;background:#fffaf4}}</style><main><h1>{title}</h1>"
            + "".join(f"<h2>{name}</h2><p>{html.escape(text)}</p>" for name, text in sections)
            + "</main></html>"
        )

    def escape(value: str) -> str:
        return re.sub(
            r"([\\\[\]()*_#!|~\x60])",
            r"\\\1",
            html.escape(" ".join(value.splitlines()), quote=False),
        )

    return (
        "# "
        + escape(story.title)
        + "\n\n"
        + "\n\n".join(f"## {name}\n\n{escape(text)}" for name, text in sections)
        + "\n"
    )
