from collections.abc import Callable

import pytest

from fastsprout.data.backend.sql import SQLQuery
from fastsprout.data.backend.sql.capabilities import (
    SQLAbilitable,
)
from fastsprout.data.capabilities.query import Expression, FieldPredicate
from fastsprout.data.streams.implementation import (
    SimpleAsyncEntityStream,
    SimpleAsyncValueStream,
)
from fastsprout.data.types import PredicateCallable
from fastsprout.testing.core import given, then, when

from .conftest import HeroEntity


class TestSQLQueryConditions:
    @given("a query combining a lower bound and a native or Python upper bound")
    def logical_query(
        self,
        operation: Callable[
            [FieldPredicate[HeroEntity], PredicateCallable[HeroEntity]],
            Expression[HeroEntity],
        ],
        python_predicate: bool,
    ) -> SQLQuery[HeroEntity]:
        upper: PredicateCallable[HeroEntity] = (
            (lambda hero: hero.age <= 7)
            if python_predicate
            else HeroEntity.age.lte(7)
        )
        return (
            SQLQuery(HeroEntity)
            .where(operation(HeroEntity.age.gte(5), upper))
            .order_by(HeroEntity.id)
        )

    @when("the logical query is consumed")
    async def logical_ids(
        self,
        sql_ability: SQLAbilitable[HeroEntity],
        logical_query: SQLQuery[HeroEntity],
    ) -> list[int]:
        return [hero.id async for hero in sql_ability.stream(logical_query)]

    @pytest.mark.parametrize(
        "operation, expected",
        [
            (SQLQuery.And, [5, 6, 7]),
            (SQLQuery.Or, list(range(10))),
            (SQLQuery.Xor, [0, 1, 2, 3, 4, 8, 9]),
            (SQLQuery.Nand, [0, 1, 2, 3, 4, 8, 9]),
        ],
    )
    @pytest.mark.parametrize("python_predicate", [False, True])
    @then("native and fallback predicates retain the same logical semantics")
    def test_query_logical_operations(
        self,
        logical_ids: list[int],
        expected: list[int],
        logical_query: SQLQuery[HeroEntity],
        python_predicate: bool,
    ) -> None:
        assert logical_ids == expected
        assert logical_query.native_conditions is not python_predicate

    @given("a membership predicate backed by a list or one-shot iterator")
    def membership(self, source_kind: str) -> FieldPredicate[HeroEntity]:
        values = [2, 7]
        source = (
            iter(values)
            if source_kind == "iterator"
            else (
                aiter(SimpleAsyncValueStream(values))
                if source_kind == "async_iterator"
                else values
            )
        )
        return HeroEntity.age.in_(source)

    @when(
        "the membership predicate is consumed twice in SQL and once in Python"
    )
    async def membership_results(
        self,
        sql_ability: SQLAbilitable[HeroEntity],
        membership: FieldPredicate[HeroEntity],
    ) -> tuple[list[HeroEntity], list[HeroEntity], list[HeroEntity]]:
        query = SQLQuery(HeroEntity).where(membership).order_by(HeroEntity.id)
        first = await sql_ability.stream(query).to_list()
        repeated = await sql_ability.stream(query).to_list()
        in_memory = (
            await SimpleAsyncEntityStream(first).filter(membership).to_list()
        )
        return first, repeated, in_memory

    @pytest.mark.parametrize(
        "source_kind", ["list", "iterator", "async_iterator"]
    )
    @then("membership sources remain reusable across SQL and Python")
    def test_reusable_membership(
        self,
        membership_results: tuple[
            list[HeroEntity], list[HeroEntity], list[HeroEntity]
        ],
    ) -> None:
        first, repeated, in_memory = membership_results
        assert [hero.id for hero in first] == [2, 7]
        assert repeated == first == in_memory

    @when("a query combines three overlapping predicates with XOR")
    async def xor_ids(
        self, sql_ability: SQLAbilitable[HeroEntity]
    ) -> list[int]:
        query = SQLQuery(HeroEntity)
        query.where(
            query.Xor(
                HeroEntity.age.gte(2),
                HeroEntity.age.gte(4),
                HeroEntity.age.gte(6),
            )
        ).order_by(HeroEntity.id)
        found = await sql_ability.stream(query).to_list()
        return [hero.id for hero in found]

    @then("XOR retains rows matching an odd number of predicates")
    def test_xor_keeps_three_matches(self, xor_ids: list[int]) -> None:
        assert xor_ids == [2, 3, 6, 7, 8, 9]
