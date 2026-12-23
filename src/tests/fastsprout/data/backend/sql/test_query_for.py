from collections.abc import AsyncIterator

import pytest

from fastsprout.core import Undefined
from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.fields.field_ref import FieldRef
from fastsprout.data import DataR
from fastsprout.data.backend.sql import SQLQuery, SQLSignpost
from fastsprout.data.backend.sql.capabilities import SQLAbilitable
from fastsprout.data.streams.protocols import AsyncEntityStreamable
from fastsprout.testing.core import given, then, when

from .conftest import CustomSQLBaseEntity, CustomSQLRecordEntity, HeroEntity


class TestQueryFor:
    @given("a query whose static entity type is wider than its concrete source")
    def specialized_query(self) -> SQLQuery[CustomSQLBaseEntity]:
        return SQLQuery(CustomSQLRecordEntity)

    @when("a parent field or cursor is used with the concrete child source")
    def mismatched_owner(
        self, specialized_query: SQLQuery[CustomSQLBaseEntity], operation: str
    ) -> TypeError | None:
        try:
            if operation == "sort":
                field = FieldRef[CustomSQLBaseEntity, str, None](
                    "code", CustomSQLBaseEntity, None
                )
                specialized_query.order_by(field)
            elif operation == "filter":
                specialized_query.where(
                    CustomSQLBaseEntity.code.eq("a")
                ).build()
            else:
                specialized_query.after(
                    CustomSQLBaseEntity(code="a", inherited="b")
                )
        except TypeError as error:
            return error
        return None

    @pytest.mark.parametrize(
        "operation, message",
        [
            ("sort", "Sort field must belong to the query entity"),
            ("cursor", "Cursor must belong to the query entity"),
            ("filter", "Filter field must belong to the stream entity"),
        ],
    )
    @then("the runtime owner guard rejects the mismatched parent")
    def test_owner_guard(
        self, mismatched_owner: TypeError | None, message: str
    ) -> None:
        assert isinstance(mismatched_owner, TypeError)
        assert isinstance(mismatched_owner, FastSproutError)
        assert str(mismatched_owner) == message

    @given("an ability bound to HeroEntity")
    def bound_ability(
        self, sql_signpost: SQLSignpost
    ) -> SQLAbilitable[HeroEntity]:
        return SQLAbilitable(sql_signpost, entity=HeroEntity)

    @when("the bound ability constructs a query")
    def owner_query(
        self, bound_ability: SQLAbilitable[HeroEntity], explicit: bool
    ) -> SQLQuery[HeroEntity]:
        return bound_ability.query_for(HeroEntity if explicit else Undefined)

    @then("the query preserves its owner and selects matching heroes")
    @pytest.mark.parametrize("explicit", [False, True])
    async def test_owner_query(
        self,
        bound_ability: SQLAbilitable[HeroEntity],
        owner_query: SQLQuery[HeroEntity],
    ) -> None:
        query = owner_query
        assert isinstance(query, SQLQuery)
        assert query.entity is HeroEntity
        query.where(HeroEntity.age.gte(8)).order_by(HeroEntity.id)
        assert [hero.id async for hero in bound_ability.stream(query)] == [8, 9]

    @when("two queries are built and only the first is changed")
    def independent_queries(
        self, bound_ability: SQLAbilitable[HeroEntity]
    ) -> tuple[SQLQuery[HeroEntity], SQLQuery[HeroEntity]]:
        first = bound_ability.query_for().where(HeroEntity.age.gte(8))
        return first, bound_ability.query_for()

    @then("new queries do not share their conditions")
    def test_queries_are_independent(
        self,
        independent_queries: tuple[SQLQuery[HeroEntity], SQLQuery[HeroEntity]],
    ) -> None:
        first, second = independent_queries
        assert first is not second
        assert second.conditions == ()

    @when("an unbound ability is asked for explicit and implicit query owners")
    def unbound_queries(
        self, sql_ability: SQLAbilitable[HeroEntity]
    ) -> tuple[SQLQuery[HeroEntity], TypeError | None]:
        explicit = sql_ability.query_for(HeroEntity)
        try:
            sql_ability.query_for()
        except TypeError as error:
            return explicit, error
        return explicit, None

    @then("query creation resolves or requires an owner")
    def test_unbound_requires_explicit_entity(
        self, unbound_queries: tuple[SQLQuery[HeroEntity], TypeError | None]
    ) -> None:
        explicit, failure = unbound_queries
        assert explicit.entity is HeroEntity
        assert isinstance(failure, TypeError)
        assert isinstance(failure, FastSproutError)
        assert "unbound ability" in str(failure)

    @when("DataR constructs an ability and its query")
    async def routed_query(
        self, sql_signpost: SQLSignpost, monkeypatch: pytest.MonkeyPatch
    ) -> AsyncIterator[
        tuple[type[HeroEntity], AsyncEntityStreamable[HeroEntity]]
    ]:
        monkeypatch.setattr(
            HeroEntity, "__signpost__", sql_signpost, raising=False
        )
        async with DataR() as datar:
            ability = datar.ability(HeroEntity)
            query = (
                ability.query_for()
                .where(HeroEntity.age.gte(8))
                .order_by(HeroEntity.id)
            )
            yield query.entity, ability.stream(query)

    @then("the routed ability retains the entity owner")
    async def test_router_binds_owner(
        self,
        routed_query: tuple[
            type[HeroEntity], AsyncEntityStreamable[HeroEntity]
        ],
    ) -> None:
        entity, stream = routed_query
        assert entity is HeroEntity
        assert [hero.id async for hero in stream] == [8, 9]
