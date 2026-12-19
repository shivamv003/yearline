from pydantic import Field

from app.analytics.metrics import Query
from app.domain.models import (
    Decision,
    Finding,
    GoalDraft,
    Model,
    Month,
    Response,
    Story,
    Tag,
    Text,
    Tone,
)
from app.retrieval.search import Snippet


class Label(Tag):
    id: str


class Labels(Model):
    labels: list[Label] = Field(max_length=20)


class Findings(Model):
    insights: list[Finding] = Field(max_length=8)


class Revision(Model):
    decision: Decision
    reasoning: Text
    finding: Finding


class Proposal(Model):
    goals: list[GoalDraft] = Field(min_length=1, max_length=4)
    assumptions: list[Text] = Field(min_length=1, max_length=5)
    uncertainties: list[Text] = Field(min_length=1, max_length=5)


class Selected(Finding):
    id: str


class Context(Model):
    records: list[Snippet] = []
    monthly: list[Month] = []
    insights: list[Selected] = []
    question: str = ""
    history: list[str] = []
    tool_result: str = ""
    note: str = ""
    pressure_months: list[int] = []
    protected: list[int] = []
    tone: Tone = "reflective"
    retry: bool = False


type Output = Labels | Findings | Query | Response | Revision | Proposal | Story
TASKS: dict[type[Model], str] = {
    Labels: "tag",
    Findings: "insights",
    Query: "route",
    Response: "answer",
    Revision: "challenge",
    Proposal: "plan",
    Story: "story",
}
