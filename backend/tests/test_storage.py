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
