from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from fastsprout.core.exceptions import FastSproutError
from fastsprout.data import DataR
from fastsprout.data.backend.sql import SQLJoinedQuery, SQLQuery, SQLSignpost
from fastsprout.data.backend.sql.entity import SQLSource
from fastsprout.data.capabilities.query import Expression, FieldPredicate
from fastsprout.data.streams.protocols import AsyncJoinedStreamable
from fastsprout.testing.core import then, when

from .base_test_joined_query import (
    BaseTestSQLJoinedQuery,
    QueryCountryEntity,
    QueryTeamEntity,
)
from .conftest import HeroEntity

type JoinedRows = AsyncJoinedStreamable[
    HeroEntity, QueryTeamEntity, QueryCountryEntity
]
type Orderings = tuple[tuple[str, bool], ...]


class TestSQLJoinedQuery(BaseTestSQLJoinedQuery):
    @when("a join has foreign fields, repeats a source or lacks its statement")
    def invalid_join(
        self, joined_source: SQLSignpost, kind: str
    ) -> TypeError | None:
        try:
            if kind == "foreign":
                SQLQuery(HeroEntity).join(
                    QueryTeamEntity, QueryCountryEntity.id == QueryTeamEntity.id
                )
            elif kind == "duplicate":
                SQLQuery(HeroEntity).join(
                    HeroEntity, HeroEntity.id == HeroEntity.id
                )
            else:
                SQLJoinedQuery[
                    SQLSource,
                    FieldPredicate[QueryTeamEntity],
                    HeroEntity,
                    QueryTeamEntity,
                ](HeroEntity).build()
        except TypeError as error:
            return error
        return None

    @pytest.mark.parametrize(
        "kind, message",
        [
            ("foreign", "Join fields must belong to the joined entities"),
            (
                "duplicate",
                "Use SQLAlchemy aliases to join the same entity twice",
            ),
            ("incomplete", "A joined query requires a SQL statement"),
        ],
    )
    @then("invalid join structures fail before executing SQL")
    def test_invalid_join(
        self, invalid_join: TypeError | None, message: str
    ) -> None:
        assert isinstance(invalid_join, TypeError)
        assert isinstance(invalid_join, FastSproutError)
        assert str(invalid_join) == message

    @when("a chained join is opened as a lazy stream")
    async def chained_stream(
        self, selects: list[str]
    ) -> AsyncIterator[JoinedRows]:
        query = (
            SQLQuery(HeroEntity)
            .join(QueryTeamEntity, HeroEntity.age == QueryTeamEntity.id)
            .join(
                QueryCountryEntity,
                QueryTeamEntity.country_id == QueryCountryEntity.id,
            )
            .order_by(HeroEntity.id)
        )
        async with DataR() as datar:
            yield datar.stream(query)

    @then("chained joins read all three entities with one lazy SQL query")
    async def test_chained_join(
        self, selects: list[str], chained_stream: JoinedRows
    ) -> None:
        assert selects == []
        rows = await chained_stream.to_list()
        assert [
            (hero.id, team.id, country.name) for hero, team, country in rows
        ] == [(3, 3, "Poland"), (4, 4, "Poland")]
        assert len(selects) == 1
        assert selects[0].count(" JOIN ") == 2

    @when("conditions and pagination are configured before or after a join")
    async def option_stream(
        self, selects: list[str], before_join: bool
    ) -> AsyncIterator[AsyncJoinedStreamable[HeroEntity, QueryTeamEntity]]:
        base = SQLQuery(HeroEntity)
        if before_join:
            base.where(HeroEntity.age.gte(3)).order_by(HeroEntity.id).offset(
                1
            ).limit(1)
        query = base.join(QueryTeamEntity, HeroEntity.age == QueryTeamEntity.id)
        if not before_join:
            query.where(HeroEntity.age.gte(3)).order_by(HeroEntity.id).offset(
                1
            ).limit(1)
        async with DataR() as datar:
            yield datar.stream(query)

    @then("conditions and pagination apply to the joined result")
    @pytest.mark.parametrize("before_join", [False, True])
    async def test_query_options(
        self,
        selects: list[str],
        option_stream: AsyncJoinedStreamable[HeroEntity, QueryTeamEntity],
    ) -> None:
        assert [(hero.id, team.id) async for hero, team in option_stream] == [
            (4, 4)
        ]
        assert len(selects) == 1

    @when(
        "a previously sorted query is joined and its cursor or sort is extended"
    )
    async def ordered_stream(
        self, selects: list[str], sql_session: AsyncSession, cursor: bool
    ) -> AsyncIterator[tuple[Orderings, Orderings, JoinedRows]]:
        first = await sql_session.get(HeroEntity, 2)
        second = await sql_session.get(HeroEntity, 1)
        assert first is not None and second is not None
        first.age, second.age = 3, 4
        await sql_session.flush()
        query = (
            SQLQuery(HeroEntity)
            .where(HeroEntity.id.in_([1, 2]))
            .order_by(HeroEntity.age)
            .join(QueryTeamEntity, HeroEntity.age == QueryTeamEntity.id)
            .join(
                QueryCountryEntity,
                QueryTeamEntity.country_id == QueryCountryEntity.id,
            )
        )
        before = query.orderings
        if cursor:
            query.after(first)
        else:
            query.order_by(HeroEntity.id)
        async with DataR() as datar:
            yield before, query.orderings, datar.stream(query)

    @then("joining retains the ordering used by cursors and later sort fields")
    @pytest.mark.parametrize("cursor", [False, True])
    async def test_ordering_metadata(
        self,
        ordered_stream: tuple[Orderings, Orderings, JoinedRows],
        cursor: bool,
    ) -> None:
        before, after, stream = ordered_stream
        assert before == (("age", False),)
        assert after == (("age", False), ("id", False))
        assert [row[0].id async for row in stream] == (
            [1] if cursor else [2, 1]
        )

    @when(
        "a joined stream is configured with fallback conditions and pagination"
    )
    async def fallback_stream(
        self,
        selects: list[str],
        condition: Expression[HeroEntity],
        before_join: bool,
    ) -> AsyncIterator[JoinedRows]:
        base = SQLQuery(HeroEntity)
        if before_join:
            base.where(condition)
        query = (
            base.join(QueryTeamEntity, HeroEntity.age == QueryTeamEntity.id)
            .join(
                QueryCountryEntity,
                QueryTeamEntity.country_id == QueryCountryEntity.id,
            )
            .order_by(HeroEntity.id)
            .offset(1)
            .limit(1)
        )
        if not before_join:
            query.where(condition)
        async with DataR() as datar:
            yield datar.stream(query)

    @then("joins evaluate fallback conditions lazily before paginating rows")
    @pytest.mark.parametrize("before_join", [False, True])
    @pytest.mark.parametrize(
        "kind", ["sync", "async", "python", "async-python"]
    )
    async def test_fallback_conditions(
        self,
        selects: list[str],
        consumed: list[int],
        kind: str,
        fallback_stream: JoinedRows,
    ) -> None:
        assert consumed == []
        assert selects == []
        assert [row[0].id for row in await fallback_stream.to_list()] == [4]
        assert len(selects) == 1
        assert [row[0].id for row in await fallback_stream.to_list()] == [4]
        assert len(selects) == 2
        assert consumed == ([3, 4] if kind in {"sync", "async"} else [])

    @when("a join participant is rebound to a different signpost instance")
    def reassigned_source(
        self,
        joined_source: SQLSignpost,
        monkeypatch: pytest.MonkeyPatch,
        scoped: bool,
    ) -> tuple[TypeError | None, TypeError | None]:
        query = SQLQuery(
            HeroEntity, source=joined_source if scoped else None
        ).join(QueryTeamEntity, HeroEntity.age == QueryTeamEntity.id)
        monkeypatch.setattr(
            QueryTeamEntity, "__signpost__", SQLSignpost(joined_source.factory)
        )
        build_error = join_error = None
        try:
            query.build()
        except TypeError as error:
            build_error = error
        try:
            SQLQuery(HeroEntity).join(
                QueryTeamEntity, HeroEntity.age == QueryTeamEntity.id
            )
        except TypeError as error:
            join_error = error
        return build_error, join_error

    @then("joins reject different signpost instances and late reassignment")
    @pytest.mark.parametrize("scoped", [False, True])
    def test_shared_source(
        self, reassigned_source: tuple[TypeError | None, TypeError | None]
    ) -> None:
        for failure in reassigned_source:
            assert isinstance(failure, TypeError)
            assert "one shared signpost" in str(failure)

    @when("a join containing a Python predicate is built as a SQL statement")
    def python_statement(self, joined_source: SQLSignpost) -> TypeError | None:
        query = SQLQuery(HeroEntity).join(
            QueryTeamEntity, HeroEntity.age == QueryTeamEntity.id
        )
        try:
            query.where(lambda hero: hero.age > 3).build()
        except TypeError as error:
            return error
        return None

    @then("Python conditions require streaming instead of SQL compilation")
    def test_python_statement(self, python_statement: TypeError | None) -> None:
        assert isinstance(python_statement, TypeError)
        assert "query execution through stream()" in str(python_statement)
