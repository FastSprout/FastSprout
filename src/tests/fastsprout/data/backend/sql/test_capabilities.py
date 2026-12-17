from collections.abc import Sequence

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from fastsprout.core import FastSproutError
from fastsprout.data.backend.sql import SQLQuery, SQLSignpost
from fastsprout.data.backend.sql.capabilities import (
    SQLAbilitable,
    SQLDeletable,
    SQLIterable,
)
from fastsprout.data.backend.sql.capabilities.updatable import (
    SQLUpdatable,
    SQLUpdatableByQuery,
)
from fastsprout.data.capabilities.protocols import (
    Deletable,
    Iterable,
    UpdatableByQueryable,
)
from fastsprout.data.streams.implementation import (
    SimpleAsyncEntityStream,
)
from fastsprout.testing.core import then, when

from .conftest import HeroEntity


class TestSQLAbilitable:
    @when("selected entities are bulk-updated from sync or async input")
    async def bulk_updated(
        self,
        sql_ability: SQLUpdatable[HeroEntity],
        sql_session: AsyncSession,
        async_source: bool,
    ) -> tuple[
        Sequence[HeroEntity],
        HeroEntity | None,
        HeroEntity | None,
        Sequence[HeroEntity],
    ]:
        entities = [
            HeroEntity(id=key, name=f"updated-{key}", age=20) for key in (7, 2)
        ]

        source = SimpleAsyncEntityStream(entities) if async_source else entities
        updated = await sql_ability.bulk_update(source)

        sql_session.expire_all()
        stored = await sql_session.get(HeroEntity, 7)
        untouched = await sql_session.get(HeroEntity, 3)
        empty = await sql_ability.bulk_update([])
        return updated, stored, untouched, empty

    @pytest.mark.parametrize("async_source", [False, True])
    @then("bulk update changes only its inputs and accepts an empty batch")
    def test_bulk_update(
        self,
        bulk_updated: tuple[
            Sequence[HeroEntity],
            HeroEntity | None,
            HeroEntity | None,
            Sequence[HeroEntity],
        ],
    ) -> None:
        updated, stored, untouched, empty = bulk_updated
        assert sorted((hero.id, hero.name, hero.age) for hero in updated) == [
            (2, "updated-2", 20),
            (7, "updated-7", 20),
        ]
        assert stored is not None and stored.name == "updated-7"
        assert untouched is not None and untouched.name == "h3"

        assert empty == []

    @when("an ability updates a missing entity")
    async def missing_update(
        self,
        capability: type[SQLUpdatable[HeroEntity]],
        sql_signpost: SQLSignpost,
    ) -> LookupError | None:
        ability = capability(sql_signpost)
        try:
            await ability.update(HeroEntity(id=100, name="Missing"))
        except LookupError as error:
            return error
        return None

    @then("updating a missing entity never inserts it")
    @pytest.mark.parametrize("capability", [SQLAbilitable, SQLUpdatable])
    async def test_update_missing_entity_does_not_insert(
        self,
        missing_update: LookupError | None,
        sql_session: AsyncSession,
    ) -> None:
        assert isinstance(missing_update, LookupError)
        assert isinstance(missing_update, FastSproutError)
        assert "No HeroEntity" in str(missing_update)
        assert await sql_session.get(HeroEntity, 100) is None

    @when("the first four selected entities are bulk-deleted")
    async def deleted_count(
        self,
        sql_ability: SQLAbilitable[HeroEntity],
        query: SQLQuery[HeroEntity],
    ) -> int:
        query.order_by(HeroEntity.id)
        found = await sql_ability.stream(query).to_list()
        return await sql_ability.bulk_delete(found[:4])

    @then("bulk deletion removes only the selected entities")
    async def test_bulk_delete(
        self,
        sql_ability: SQLAbilitable[HeroEntity],
        query: SQLQuery[HeroEntity],
        deleted_count: int,
    ) -> None:
        remaining = await sql_ability.stream(query).to_list()
        assert deleted_count == 4
        assert [hero.id for hero in remaining] == list(range(4, 10))

    @when("a selected query is deleted")
    async def deleted_by_query(
        self,
        capability: type[SQLDeletable[HeroEntity]],
        sql_signpost: SQLSignpost,
        selected_query: SQLQuery[HeroEntity],
    ) -> int:
        ability: Deletable[HeroEntity, SQLQuery[HeroEntity]] = capability(
            sql_signpost
        )
        return await ability.delete_by_query(selected_query)

    @pytest.mark.parametrize("capability", [SQLAbilitable, SQLDeletable])
    @then("query deletion removes only the selected rows")
    async def test_delete_by_query(
        self, deleted_by_query: int, sql_session: AsyncSession
    ) -> None:
        assert deleted_by_query == 2
        assert await sql_session.get(HeroEntity, 6) is None
        assert await sql_session.get(HeroEntity, 7) is None
        assert await sql_session.get(HeroEntity, 5) is not None
        assert await sql_session.get(HeroEntity, 8) is not None

    @when("the selected rows are iterated individually and in chunks")
    async def iterated(
        self,
        capability: type[SQLIterable[HeroEntity]],
        sql_signpost: SQLSignpost,
        selected_query: SQLQuery[HeroEntity],
    ) -> tuple[list[int], list[list[int]]]:
        ability: Iterable[HeroEntity, SQLQuery[HeroEntity]] = capability(
            sql_signpost
        )
        found = [hero.id async for hero in ability.iter(selected_query)]
        chunks = [
            [hero.id for hero in chunk]
            async for chunk in ability.iter_per(selected_query, chunk_size=1)
        ]
        return found, chunks

    @pytest.mark.parametrize("capability", [SQLAbilitable, SQLIterable])
    @then("iteration and chunking preserve the selected row order")
    def test_iter(self, iterated: tuple[list[int], list[list[int]]]) -> None:
        found, chunks = iterated
        assert found == [6, 7]
        assert chunks == [[6], [7]]

    @when("the selected rows receive a field assignment")
    async def updated_by_query(
        self,
        capability: type[SQLUpdatableByQuery[HeroEntity]],
        sql_signpost: SQLSignpost,
        selected_query: SQLQuery[HeroEntity],
        assign: bool,
    ) -> int:
        ability: UpdatableByQueryable[HeroEntity, SQLQuery[HeroEntity]] = (
            capability(sql_signpost)
        )
        assignments = (HeroEntity.name.set("updated"),) if assign else ()
        return await ability.update_by_query(selected_query, *assignments)

    @pytest.mark.parametrize("assign", [False, True])
    @pytest.mark.parametrize("capability", [SQLAbilitable, SQLUpdatableByQuery])
    @then("query updates preserve every non-selected row")
    async def test_update_by_query(
        self, updated_by_query: int, sql_session: AsyncSession, assign: bool
    ) -> None:
        assert updated_by_query == (2 if assign else 0)
        sql_session.expire_all()
        for key in range(10):
            hero = await sql_session.get(HeroEntity, key)
            assert hero is not None
            assert hero.name == (
                "updated" if assign and key in (6, 7) else f"h{key}"
            )
