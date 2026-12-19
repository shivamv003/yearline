import pytest

from app.core.config import Problem
from app.domain.models import Model, Story
from app.llm.fake import FakeLLMClient
from app.llm.schemas import Context
from app.privacy.rules import Rule, apply, leaks
from app.services.analysis import analyze
from app.services.story import export, write_story
from tests.test_analysis import sample


def draft(s: str) -> Story:
    return Story(title=s, highlights="a", growth="b", turning_points="c", looking_ahead="d")


class Leaky:
    def __init__(self) -> None:
        self.count = 0

    async def generate[T: Model](self, schema: type[T], context: Context) -> T:
        self.count += 1
        assert "orchidvault" not in context.model_dump_json().lower()
        return schema.model_validate(draft("OrchidVault").model_dump())


async def test_leak_gate() -> None:
    ws = sample()
    bad = Leaky()
    with pytest.raises(Problem, match="blocked"):
        await write_story(ws, bad, "upbeat")
    assert bad.count == 2 and ws.review.story is None
    client = FakeLLMClient()
    await analyze(ws, client)
    await write_story(ws, client, "reflective")
    assert ws.review.story
    for marker in ("OrchidVault", "Marlowe", "734.93", "89451"):
        assert marker not in ws.review.story.model_dump_json()
    assert apply(ws, Rule(keyword="launch", visibility="private")) > 0
    assert not ws.review.story and not ws.review.insights


def test_scanner() -> None:
    for term in ("new...   hidden secret place", "Cypress", "13,247.56"):
        assert leaks(draft(term), ["Cypress trip to New hidden secret place for 13247.56"])
    for fmt in [True, False]:
        assert "<script>" not in export(draft("<script>alert(1)</script>"), fmt)
