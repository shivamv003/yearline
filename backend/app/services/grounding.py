from app.core.config import Problem
from app.domain.models import Citation, Confidence, Evidence, Finding, InsightVersion


def validate[T: Citation](draft: T, rows: list[Evidence]) -> T:
    by_id = {r.id: r for r in rows}
    ids = list(dict.fromkeys(draft.evidence_ids))
    if not ids or not set(ids) <= by_id.keys():
        raise Problem(
            "unsupported",
            "The model did not supply valid evidence. Try a different question or add sources.",
        )
    days = sorted({d.date() for key in ids if (d := by_id[key].timestamp)})
    spread = (days[-1] - days[0]).days if days else 0
    levels: tuple[Confidence, ...] = ("low", "medium", "high")
    cap = 2 if len(ids) >= 4 and spread >= 30 else 1 if len(ids) >= 2 and spread >= 1 else 0
    draft.confidence = levels[min(cap, levels.index(draft.confidence))]
    draft.evidence_ids = ids
    if cap == 0:
        warning = "Thin evidence — fewer than two distinct dated days support this."
        draft.caveats = [warning, *[c for c in draft.caveats if c != warning][:5]]
    return draft


def version(finding: Finding, rows: list[Evidence], number: int, private: bool) -> InsightVersion:
    return InsightVersion(
        **validate(finding, rows).model_dump(),
        version=number,
        derived_from_private=private
        or any(r.visibility == "private" for r in rows if r.id in finding.evidence_ids),
    )
