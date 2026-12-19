from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

type Visibility = Literal["public", "private"]
type Confidence = Literal["low", "medium", "high"]
type Decision = Literal["revised", "defended", "needs_more_evidence"]
type Tone = Literal["reflective", "upbeat", "concise"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Evidence(Model):
    id: str
    source_type: str
    source: str
    timestamp: datetime | None
    text: str
    metadata: dict[str, str]
    visibility: Visibility
    content_hash: str


class Tag(Model):
    theme: Text
    mood: Text
    energy: Literal["low", "neutral", "high"]
    notable: bool


class Month(Model):
    month: str
    entries: int
    events: int
    hours: float
    spend: float
    expenses: int
    drained: int
    energized: int
    examples: list[str]
    unusual_load: bool = False
    entry_change: int | None = None


class Citation(Model):
    evidence_ids: list[str] = Field(max_length=12)
    confidence: Confidence
    caveats: list[Text] = Field(max_length=6)


class Finding(Citation):
    type: Literal["pattern", "turning_point", "blind_spot"]
    claim: Text
    time_span: Text


class InsightVersion(Finding):
    version: int
    derived_from_private: bool
    decision: Decision | None = None
    reasoning: str = ""
    user_context: str = ""


class Insight(Model):
    id: str
    versions: list[InsightVersion]
    pinned: int | None = None

    @property
    def selected(self) -> InsightVersion:
        return self.versions[(self.pinned or len(self.versions)) - 1]


class Response(Citation):
    answer: Text


class Answer(Response):
    question: str
    calculation: str = ""
    derived_from_private: bool


class Milestone(Model):
    month: int = Field(ge=1, le=12)
    action: Text


class GoalDraft(Model):
    title: Text
    insight_ids: list[str] = Field(min_length=1, max_length=5)
    milestones: list[Milestone] = Field(min_length=4, max_length=4)
    habit: Text
    risk: Text
    mitigation: Text


class Goal(GoalDraft):
    evidence_ids: list[str]
    derived_from_private: bool


class Plan(Model):
    goals: list[Goal]
    assumptions: list[str]
    uncertainties: list[str]
    warnings: list[str]
    constraints: str
    derived_from_private: bool


class Story(Model):
    title: Text
    highlights: Text
    turning_points: Text
    growth: Text
    looking_ahead: Text


class Review(Model):
    version: int = 0
    months: list[Month] = []
    insights: list[Insight] = []
    gaps: list[str] = []
    chat: list[Answer] = []
    plan: Plan | None = None
    story: Story | None = None
    tone: Tone = "reflective"
    tags: dict[str, Tag] = {}
    tokens: int = 0
    notices: list[str] = []

    def changed(self, *, new_data: bool = False) -> None:
        self.version += 1
        self.insights = []
        self.gaps = []
        self.chat = []
        self.plan = None
        self.story = None
        if new_data:
            self.months = []
