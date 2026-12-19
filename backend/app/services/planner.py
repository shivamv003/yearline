import calendar
import re
from collections import Counter

from app.analytics.metrics import pressure
from app.core.config import Problem
from app.domain.models import Goal, Plan
from app.llm.client import LLMClient
from app.llm.schemas import Context, Proposal
from app.services.analysis import selected
from app.storage.repository import Workspace


async def plan(ws: Workspace, client: LLMClient, note: str) -> None:
    state = ws.review
    if not state.insights:
        raise Problem("empty", "Generate insights before making a plan.")
    busy = pressure(state.months)
    protect = [i for i in range(1, 13) if re.search(rf"\b{calendar.month_name[i]}\b", note, re.I)]
    context = Context(
        note=note,
        pressure_months=busy,
        protected=protect,
        insights=selected(ws),
        monthly=state.months[:36],
    )
    if state.plan:
        context.history = [g.title for g in state.plan.goals]
    result = await client.generate(Proposal, context)
    goals = []
    warnings = []
    used: Counter[int] = Counter()
    items = {i.id: i.selected for i in state.insights}
    personal = (
        bool(note)
        or any(r.visibility == "private" for r in ws.rows)
        or any(i.derived_from_private for i in items.values())
    )
    limit = len(result.goals)
    if re.search(r"\b(fewer|one goal|single goal|only 1)\b", note, re.I):
        limit = 1
    for draft in result.goals[:limit]:
        if not set(draft.insight_ids) <= items.keys() or {
            (m.month - 1) // 3 for m in draft.milestones
        } != {0, 1, 2, 3}:
            raise Problem(
                "invalid_plan",
                "The plan lacked valid links or quarterly coverage. Please regenerate.",
            )
        ids = list(dict.fromkeys(e for key in draft.insight_ids for e in items[key].evidence_ids))
        if not ids or not set(ids) <= {r.id for r in ws.rows}:
            raise Problem("invalid_plan", "A supporting source was unavailable.")
        for step in sorted(draft.milestones, key=lambda m: m.month):
            quarter = (step.month - 1) // 3
            available = [m for m in range(quarter * 3 + 1, quarter * 3 + 4) if m not in protect]
            if not available:
                raise Problem(
                    "protected", "Leave at least one month free per quarter for a milestone."
                )
            step.month = min(available, key=lambda m: (m in busy, used[m], m != step.month))
            used[step.month] += 1
            if step.month in busy or used[step.month] > 1:
                warnings.append(
                    f"{calendar.month_name[step.month]} may be overloaded. Reduce or defer a goal."
                )
        draft.milestones.sort(key=lambda m: m.month)
        goals.append(Goal(**draft.model_dump(), evidence_ids=ids, derived_from_private=personal))
    if busy:
        result.assumptions.append(
            "Previous pressure months may be busy again — "
            + ", ".join(calendar.month_name[m] for m in busy)
            + "."
        )
    state.plan = Plan(
        goals=goals,
        assumptions=result.assumptions,
        uncertainties=result.uncertainties,
        warnings=list(dict.fromkeys(warnings)),
        constraints=note,
        derived_from_private=personal,
    )
