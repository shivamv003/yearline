from datetime import date

import pytest

from app.core.config import Problem
from app.ingestion.parse import Upload, ingest
from app.llm.fake import FakeLLMClient
from app.privacy.rules import Rule, apply
from app.services.analysis import analyze
from app.services.challenge import challenge
from app.services.planner import plan
from app.services.story import write_story
from tests.test_analysis import sample


def test_zoned_event_and_bad_neighbor() -> None:
    file = Upload(
        name="export.ics",
        data="BEGIN:VCALENDAR\nBEGIN:VEVENT\nCLASS:PRIVATE\nDTSTART;TZID=Asia/Kolkata:20250714T043000\nSUMMARY:Dawn\nEND:VEVENT\nBEGIN:VEVENT\nEND:VEVENT\nEND:VCALENDAR",
    )
    rows, reports = ingest([file], [], 10)
    assert rows[0].timestamp and rows[0].timestamp.hour == 23 and rows[0].timestamp.day == 13
    assert rows[0].visibility == "private" and reports[0].skipped == 1


async def test_private_and_public_dependencies() -> None:
    ws = sample()
    client = FakeLLMClient()
    await analyze(ws, client)
    assert ws.review.months[2].unusual_load
    key = ws.review.insights[0].id
    await challenge(ws, client, key, "Travel with CalicoMoon made March hard", True)
    await plan(ws, client, "one goal")
    assert ws.review.plan and "travel" in ws.review.plan.goals[0].title
    await write_story(ws, client, "upbeat")
    assert ws.review.story and "CalicoMoon" not in ws.review.story.model_dump_json()
    assert (
        apply(ws, Rule(start=date(2025, 1, 1), end=date(2025, 12, 31), visibility="private")) == 43
    )
    with pytest.raises(Problem, match="No public"):
        await write_story(ws, client, "reflective")
    await analyze(ws, client)
    assert all(i.selected.derived_from_private for i in ws.review.insights)
