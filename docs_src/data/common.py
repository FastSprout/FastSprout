"""SQLite setup shared by the tutorial's persistence examples."""

import typing

from fastsprout.core import (
    Field,
    ReadField,
    asynccontextmanager,
    inject_depends,
)
from fastsprout.data import DataR, provide_datar
from fastsprout.data.backend.sql import (
    SQLEntity,
    SQLField,
    SQLSignpost,
    async_sessionmaker,
    create_async_engine,
)
from fastsprout.data.backend.sql.entity import SQL_ENTITY_REGISTRY

engine = create_async_engine("sqlite+aiosqlite:///:memory:")
store = SQLSignpost(async_sessionmaker(engine, expire_on_commit=False))


class TaskEntity(SQLEntity[int]):
    __signpost__ = store

    id: ReadField[int] = SQLField(primary_key=True)
    title: Field[str]
    completed: Field[bool] = Field(default=False)


@asynccontextmanager
async def database() -> typing.AsyncIterator[None]:
    inject_depends.dependency_providers[DataR] = provide_datar
    try:
        async with engine.begin() as connection:
            await connection.run_sync(SQL_ENTITY_REGISTRY.metadata.create_all)
        yield
    finally:
        await engine.dispose()
