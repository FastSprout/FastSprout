from collections.abc import Sequence

import pytest
from sqlalchemy.exc import MultipleResultsFound, NoResultFound

from fastsprout.core import FastSproutError
from fastsprout.data.backend.sql import SQLQuery, SQLSignpost
from fastsprout.data.backend.sql.capabilities import SQLAbilitable, SQLFindable
from fastsprout.data.capabilities.protocols import Findable
from fastsprout.testing.core import then, when

from .conftest import HeroEntity


class TestSQLFindable:
    @when("the first row and all rows are requested for the selected query")
    async def found(
        self,
        capability: type[SQLFindable[HeroEntity]],
        sql_signpost: SQLSignpost,
        selected_query: SQLQuery[HeroEntity],
    ) -> tuple[HeroEntity | None, Sequence[HeroEntity]]:
        ability: Findable[HeroEntity, SQLQuery[HeroEntity]] = capability(
            sql_signpost
        )
        first = await ability.find_first(selected_query)
        found = await ability.find_all(selected_query)
        return first, found

    @pytest.mark.parametrize("capability", [SQLAbilitable, SQLFindable])
    @then("find operations preserve query ordering and pagination")
    def test_find_first(
        self, found: tuple[HeroEntity | None, Sequence[HeroEntity]]
    ) -> None:
        first, rows = found
        assert first is not None
        assert first.id == 6
        assert [hero.id for hero in rows] == [6, 7]

    @when("exactly one row is requested with a configured result limit")
    async def exactly_one(
        self,
        capability: type[SQLFindable[HeroEntity]],
        sql_signpost: SQLSignpost,
        selected_query: SQLQuery[HeroEntity],
        row_limit: int,
    ) -> HeroEntity | MultipleResultsFound | NoResultFound:
        ability: Findable[HeroEntity, SQLQuery[HeroEntity]] = capability(
            sql_signpost
        )
        try:
            return await ability.find_exactly_one(
                selected_query.limit(row_limit)
            )
        except (MultipleResultsFound, NoResultFound) as error:
            return error

    @pytest.mark.parametrize("capability", [SQLAbilitable, SQLFindable])
    @pytest.mark.parametrize("row_limit", [0, 1, 2])
    @then("exactly-one distinguishes missing, unique and ambiguous results")
    def test_find_exactly_one(
        self,
        exactly_one: HeroEntity | MultipleResultsFound | NoResultFound,
        row_limit: int,
    ) -> None:
        if row_limit == 0:
            assert isinstance(exactly_one, NoResultFound)
            assert isinstance(exactly_one, FastSproutError)
        elif row_limit == 2:
            assert isinstance(exactly_one, MultipleResultsFound)
            assert isinstance(exactly_one, FastSproutError)
        else:
            assert isinstance(exactly_one, HeroEntity)
            assert exactly_one.id == 6

    @when("the first row of an empty query is requested")
    async def missing_first(
        self,
        capability: type[SQLFindable[HeroEntity]],
        sql_signpost: SQLSignpost,
        selected_query: SQLQuery[HeroEntity],
    ) -> HeroEntity | None:
        ability: Findable[HeroEntity, SQLQuery[HeroEntity]] = capability(
            sql_signpost
        )
        return await ability.find_first(selected_query.limit(0))

    @pytest.mark.parametrize("capability", [SQLAbilitable, SQLFindable])
    @then("find-first returns None for an empty query")
    def test_find_first_missing(self, missing_first: HeroEntity | None) -> None:
        assert missing_first is None
