from app.llm.fake import FakeLLMClient
from app.services.qa import ask
from tests.test_analysis import sample


async def test_questions() -> None:
    ws = sample()
    client = FakeLLMClient()
    answer = await ask(ws, client, "Which months drained me most, and why?")
    assert "March" in answer.answer and "September" in answer.answer and "meetings" in answer.answer
    assert answer.evidence_ids and answer.derived_from_private
    assert "458" in (await ask(ws, client, "How much did I spend in March?")).answer
    assert "doesn't show" in (await ask(ws, client, "What about July?")).answer
    assert "doesn't show" in (await ask(ws, client, "What about Antarctica?")).answer
    assert len(ws.review.chat) == 4
    assert "616" in (await ask(ws, client, "How much did I spend on travel?")).answer
