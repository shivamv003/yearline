import pytest

from app.core.config import Problem
from app.storage.repository import SQLRepository


async def test_expiry_and_stale_write() -> None:
    clock = [1.0]
    repo = SQLRepository("sqlite+aiosqlite://", lambda: clock[0], 10)
    await repo.start()
    a = await repo.load("a")
    await repo.save(a)
    stale = await repo.load("a")
    await repo.save(a)
    with pytest.raises(Problem):
        await repo.save(stale)
    assert (await repo.load("b")).revision == 0
    clock[0] += 11
    await repo.cleanup()
    assert (await repo.load("a")).revision == 0
    await repo.close()


async def test_expired_session_can_restart_before_sweep_without_inheriting_rows() -> None:
    from tests.test_analysis import sample

    clock = [1.0]
    repo = SQLRepository("sqlite+aiosqlite://", lambda: clock[0], 10)
    await repo.start()
    original = sample()
    await repo.save(original, write_rows=True)
    clock[0] += 11
    fresh = await repo.load(original.key)
    concurrent = await repo.load(original.key)
    await repo.save(fresh)
    with pytest.raises(Problem, match="Refresh"):
        await repo.save(concurrent)
    assert not (await repo.load(original.key)).rows
    await repo.close()
