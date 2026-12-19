"""Deterministic offline examples. No network calls or learned inference."""

import calendar
import re

from app.analytics.metrics import Query, label
from app.domain.models import Finding, GoalDraft, Milestone, Model, Response, Story
from app.llm.schemas import Context, Findings, Label, Labels, Output, Proposal, Revision
from app.retrieval.search import Snippet


def classify(r: Snippet) -> Label:
    text = r.text.casefold()
    low = re.search(r"drain|tired|exhaust|overwhelm|burnout|stress|fatigue|worn out|anxious", text)
    high = re.search(r"energized|rested|proud|excited|happy|thriv", text)
    return Label(
        id=r.id,
        energy="low" if low else "high" if high else "neutral",
        theme="meetings"
        if re.search("meeting|call|review", text)
        else "focus"
        if "focus" in text
        else "activity",
        mood="strained" if low else "positive" if high else "unspecified",
        notable=bool(
            re.search("started|shipped|switched|launched|released|changed|began|finished", text)
        ),
    )


def findings(c: Context) -> Findings:
    result: list[Finding] = []

    def add(kind: str, claim: str, records: list[Snippet], limit: str) -> None:
        refs = records[:8]
        result.append(
            Finding.model_validate(
                dict(
                    type=kind,
                    claim=claim,
                    evidence_ids=[r.id for r in refs],
                    time_span=" · ".join(dict.fromkeys(label(r.month) for r in refs)),
                    confidence="high",
                    caveats=[limit],
                )
            )
        )

    low = [r for r in c.records if r.energy == "low"]
    if low:
        peaks = sorted({r.month for r in low}, key=lambda m: (-sum(r.month == m for r in low), m))
        names = " and ".join(label(m) for m in peaks[:2])
        calls = [r for r in low if r.theme == "meetings"]
        detail = " Several notes also mention meetings or calls." if len(calls) >= 2 else ""
        add(
            "pattern",
            f"Low energy shows up in {names}.{detail}",
            sorted(low, key=lambda r: r.month),
            "These are self-reports, not a measure of every working day.",
        )
    changes = [r for r in c.records if r.notable and "focus" in r.text.lower()]
    changes = changes or [r for r in c.records if r.notable]
    if changes:
        pivot = changes[0]
        add(
            "turning_point",
            f"A change in {label(pivot.month)} stands out. “{pivot.text[:160]}”",
            [pivot] + [r for r in c.records if r.energy == "high" and r.month > pivot.month][:2],
            "Later entries cannot establish cause.",
        )
    high = [r for r in c.records if r.energy == "high"]
    if high:
        add(
            "pattern",
            f"One clue to what restored energy comes from {label(high[0].month)}. “{high[0].text[:150]}”",
            high,
            "Positive mentions are an incomplete picture.",
        )
    if c.records:
        r = next((r for r in c.records if "handover" in r.text.lower()), c.records[0])
        add(
            "blind_spot",
            f"The longer-term impact of this entry is unclear. “{r.text[:140]}”",
            [r],
            "A follow-up on the outcome would help.",
        )
    return Findings(insights=result)


def route(c: Context) -> Query:
    q = c.question.lower()
    options = {
        "drained": "drain|tired|exhaust|stress|overwhelm",
        "spend": "spen[dt]|expenses?|cost",
        "hours": "hours?|time spent",
        "energized": "energy|energiz|rested",
        "events": "meetings?|events?|calendar",
        "entries": "how often|entries|how many",
    }
    metric = next((k for k, v in options.items() if re.search(v, q)), "search")
    month = next(
        (i for i in range(1, 13) if re.search(r"\b" + calendar.month_name[i].lower() + r"\b", q)),
        None,
    )
    if month and metric == "search" and c.history and "what about" in q:
        metric = route(Context(question=c.history[-2])).metric
    category = re.search(r"\b(?:on|for)\s+([a-z]+)", q) if metric == "spend" else None
    dates = re.findall(r"\d{4}-\d\d-\d\d", q)
    terms = [
        w
        for w in re.findall(r"\w{3,}", q)
        if w
        not in "how why that who this the was were when did what with about year which months most and for tell have show from".split()
    ]
    return Query.model_validate(
        dict(
            metric=metric,
            month=month,
            start=dates[0] if dates else None,
            end=dates[-1] if dates else None,
            terms=terms[:8],
            contains=category[1] if category else "",
        )
    )


def answer(c: Context) -> Response:
    refs = c.records[:4]
    if not c.tool_result:
        terms = set(route(c).terms)
        refs = [r for r in c.records if terms.intersection(re.findall(r"\w+", r.text.lower()))][:3]
    text = " ".join(f"{label(r.month)} — “{r.text[:135]}”" for r in refs[:3])
    return Response(
        answer=(c.tool_result + " " + text).strip()[:1190] or "The data doesn't show this.",
        evidence_ids=[r.id for r in refs],
        confidence="medium",
        caveats=["These examples show context, not proof of cause."],
    )


def revise(c: Context) -> Revision:
    old = c.insights[0]
    finding = Finding.model_validate(old.model_dump(exclude={"id"}))
    if (
        re.search(r"\b(no|never|none|didn't|false)\b", c.note.lower())
        and len(finding.evidence_ids) >= 2
    ):
        return Revision(
            decision="defended",
            reasoning="Multiple entries still support the observation. They do not establish a cause.",
            finding=finding,
        )
    if len(c.note.split()) < 4 or "?" in c.note:
        return Revision(
            decision="needs_more_evidence",
            reasoning="A dated example would help resolve the disagreement.",
            finding=finding,
        )
    finding.claim = f"{finding.claim[:360]} Your account adds another possible explanation — “{c.note[:220]}”. The entries alone cannot confirm it."
    finding.confidence = "low"
    return Revision(
        decision="revised",
        reasoning="The original entries support the observation. Your explanation is a separate possibility and remains unverified.",
        finding=finding,
    )


def propose(c: Context) -> Proposal:
    goals = []
    fewer = re.search(r"fewer|one|single|less|only 1", c.note.lower())
    for i, item in enumerate(c.insights[: 1 if fewer else 2]):
        recovery = "energy" in item.claim.lower()
        travel = "travel" in item.claim.lower() or "trip" in item.claim.lower()
        title = (
            "Build recovery into travel weeks"
            if travel
            else "Protect recovery time"
            if recovery
            else "Follow up on key changes"
            if not i
            else "Measure what works"
        )
        habit = (
            "Keep the first morning after each trip free of calls."
            if travel
            else "Reserve one meeting-free morning each week."
            if recovery
            else "Write one Friday note about the outcome of a change."
        )
        steps = [
            "Try the habit for two weeks",
            "Review four weeks of notes",
            "Keep one useful change",
            "Compare results with the first trial",
        ]
        milestones = []
        for q, action in enumerate(steps):
            options = list(range(q * 3 + 1, q * 3 + 4))
            month = next(
                (m for m in options[i:] + options[:i] if m not in c.protected + c.pressure_months),
                options[0],
            )
            milestones.append(Milestone(month=month, action=action))
        goals.append(
            GoalDraft(
                title=title,
                habit=habit,
                insight_ids=[item.id],
                milestones=milestones,
                risk="Busy weeks may displace the habit.",
                mitigation="Keep a ten-minute version for busy weeks.",
            )
        )
    return Proposal(
        goals=goals,
        assumptions=["Past busy months may repeat. Start with one small experiment per goal."],
        uncertainties=["A partial calendar cannot predict available hours."],
    )


def narrative(c: Context) -> Story:
    short = c.tone == "concise"
    upbeat = c.tone == "upbeat"
    first = next((r for r in c.records if classify(r).energy == "high"), c.records[0])
    pivot = next(
        (
            r
            for r in c.records
            if classify(r).notable and r.id != first.id and "focus" in r.text.lower()
        ),
        None,
    ) or next((r for r in c.records if classify(r).notable and r.id != first.id), None)
    insight = next((x for x in c.insights if x.type == "pattern"), None)
    return Story(
        title="A year of small wins"
        if upbeat
        else "My year in brief"
        if short
        else "What stayed with me",
        highlights=(
            "A moment worth celebrating! "
            if upbeat
            else ""
            if short
            else "Looking back, one note stays with me. "
        )
        + first.text[:200],
        turning_points=(
            f"{label(pivot.month)} — {pivot.text[:190]}"
            if pivot
            else "I can’t point to a single turning point in these notes."
        ),
        growth="I learned to notice the pressure behind my schedule. " + insight.claim[:320]
        if insight and "energy" in insight.claim.lower()
        else insight.claim[:320]
        if insight
        else "I’m learning to look for what changed after each event.",
        looking_ahead="Keep a weekly reflection."
        if short
        else "Next year I’ll take a few minutes each Friday to notice what helped and what I want to change.",
    )


class FakeLLMClient:
    async def generate[T: Model](self, schema: type[T], context: Context) -> T:
        result: Output
        if schema is Labels:
            result = Labels(labels=[classify(r) for r in context.records])
        elif schema is Findings:
            result = findings(context)
        elif schema is Query:
            result = route(context)
        elif schema is Response:
            result = answer(context)
        elif schema is Revision:
            result = revise(context)
        elif schema is Proposal:
            result = propose(context)
        elif schema is Story:
            result = narrative(context)
        else:
            raise ValueError("Unknown task")
        return schema.model_validate(result.model_dump())
