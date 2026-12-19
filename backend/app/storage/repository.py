from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import Column, Float, Integer, MetaData, String, Table, Text, delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Problem
from app.domain.models import Evidence, Review

schema = MetaData()
sessions = Table(
    "sessions",
    schema,
    Column("session_id", String(64), primary_key=True),
    Column("expires", Float, index=True),
    Column("revision", Integer),
    Column("review", Text),
)
records = Table(
    "records",
    schema,
    Column("session_id", String(64), primary_key=True, index=True),
    Column("id", String(32), primary_key=True),
    Column("timestamp", Float, index=True),
    Column("content_hash", String(64), index=True),
    Column("body", Text),
)


@dataclass
class Workspace:
    key: str
    revision: int
    review: Review
    rows: list[Evidence]


class Repository(Protocol):
    async def load(self, key: str) -> Workspace: ...
    async def save(self, ws: Workspace, *, write_rows: bool = False) -> None: ...
    async def erase(self, key: str) -> None: ...
    async def cleanup(self) -> None: ...
    async def start(self) -> None: ...
    async def close(self) -> None: ...


class SQLRepository:
    def __init__(self, url: str, now: Callable[[], float], ttl: int):
        self.engine = create_async_engine(url, hide_parameters=True)
        self.now = now
        self.ttl = ttl

    async def start(self) -> None:
        async with self.engine.begin() as conn:
            await conn.run_sync(schema.create_all)
        await self.cleanup()

    async def close(self) -> None:
        await self.engine.dispose()

    async def load(self, key: str) -> Workspace:
        async with self.engine.begin() as conn:
            row = (
                await conn.execute(
                    select(sessions).where(
                        sessions.c.session_id == key, sessions.c.expires > self.now()
                    )
                )
            ).first()
            if not row:
                return Workspace(key, 0, Review(), [])
            data = await conn.scalars(
                select(records.c.body)
                .where(records.c.session_id == key)
                .order_by(records.c.timestamp, records.c.id)
            )
            return Workspace(
                key,
                row.revision,
                Review.model_validate_json(row.review),
                [Evidence.model_validate_json(r) for r in data],
            )

    async def save(self, ws: Workspace, *, write_rows: bool = False) -> None:
        values = dict(
            revision=ws.revision + 1,
            review=ws.review.model_dump_json(),
            expires=self.now() + self.ttl,
        )
        async with self.engine.begin() as conn:
            if ws.revision:
                saved = await conn.execute(
                    update(sessions)
                    .where(
                        sessions.c.session_id == ws.key,
                        sessions.c.revision == ws.revision,
                        sessions.c.expires > self.now(),
                    )
                    .values(**values)
                )
                if saved.rowcount != 1:
                    raise Problem("conflict", "Your review changed. Refresh and try again.", 409)
            else:
                # A cookie may outlive its review between scheduled cleanups.
                expired = await conn.execute(
                    delete(sessions).where(
                        sessions.c.session_id == ws.key, sessions.c.expires <= self.now()
                    )
                )
                if expired.rowcount:
                    await conn.execute(delete(records).where(records.c.session_id == ws.key))
                try:
                    await conn.execute(sessions.insert().values(session_id=ws.key, **values))
                except IntegrityError as exc:
                    raise Problem(
                        "conflict", "Your review changed. Refresh and try again.", 409
                    ) from exc
            if write_rows:
                await conn.execute(delete(records).where(records.c.session_id == ws.key))
                if ws.rows:
                    await conn.execute(
                        records.insert(),
                        [
                            dict(
                                session_id=ws.key,
                                id=e.id,
                                timestamp=e.timestamp.timestamp() if e.timestamp else None,
                                content_hash=e.content_hash,
                                body=e.model_dump_json(),
                            )
                            for e in ws.rows
                        ],
                    )
        ws.revision += 1

    async def erase(self, key: str) -> None:
        async with self.engine.begin() as conn:
            await conn.execute(delete(records).where(records.c.session_id == key))
            await conn.execute(delete(sessions).where(sessions.c.session_id == key))

    async def cleanup(self) -> None:
        cutoff = self.now()
        async with self.engine.begin() as conn:
            expired = select(sessions.c.session_id).where(sessions.c.expires <= cutoff)
            await conn.execute(delete(records).where(records.c.session_id.in_(expired)))
            await conn.execute(delete(sessions).where(sessions.c.expires <= cutoff))
