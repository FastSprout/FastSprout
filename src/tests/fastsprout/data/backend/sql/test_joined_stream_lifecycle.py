from collections.abc import AsyncIterator

import pytest

from fastsprout.core import Depends
from fastsprout.data import DataR
from fastsprout.data.backend.sql import SQLJoinedQuery, SQLQuery, SQLSignpost
from fastsprout.data.backend.sql.entity import SQLSource
from fastsprout.data.capabilities.query import FieldPredicate
from fastsprout.data.exceptions import NoSessionError
from fastsprout.data.streams.protocols import AsyncJoinedStreamable
from fastsprout.testing.core import then, when

from .base_test_joined_query import (
    BaseTestSQLJoinedQuery,
    QueryTeamEntity,
)
from .conftest import HeroEntity


class TestJoinedStreamLifecycle(BaseTestSQLJoinedQuery):
    @when("the DataR context is closed before its joined stream is consumed")
    async def closed_stream(
        self, joined_source: SQLSignpost
    ) -> AsyncJoinedStreamable[HeroEntity, QueryTeamEntity]:
        query = SQLQuery(HeroEntity).join(
            QueryTeamEntity, HeroEntity.age == QueryTeamEntity.id
        )
        async with DataR() as datar:
            stream = datar.stream(query)
        return stream

    @then("joined streams cannot outlive their DataR context")
    async def test_closed_context(
        self, closed_stream: AsyncJoinedStreamable[HeroEntity, QueryTeamEntity]
    ) -> None:
        with pytest.raises(NoSessionError):
            await closed_stream.to_list()

    @when("a joined stream is opened with a permitting or rejecting dependency")
    async def guarded_stream(
        self, selects: list[str], allowed: bool
    ) -> AsyncIterator[
        tuple[
            AsyncJoinedStreamable[HeroEntity, QueryTeamEntity],
            list[type[HeroEntity]],
        ]
    ]:
        checked: list[type[HeroEntity]] = []

        async def check(
            query: SQLJoinedQuery[
                SQLSource,
                FieldPredicate[QueryTeamEntity],
                HeroEntity,
                QueryTeamEntity,
            ],
        ) -> None:
            checked.append(query.entity)
            if not allowed:
                raise PermissionError("Denied")

        query = SQLQuery(HeroEntity).join(
            QueryTeamEntity, HeroEntity.age == QueryTeamEntity.id
        )
        async with DataR(dependencies=[Depends(check)]) as datar:
            yield datar.stream(query), checked

    @then("DataR dependencies run lazily and can block the joined read")
    @pytest.mark.parametrize("allowed", [False, True])
    async def test_dependencies(
        self,
        selects: list[str],
        allowed: bool,
        guarded_stream: tuple[
            AsyncJoinedStreamable[HeroEntity, QueryTeamEntity],
            list[type[HeroEntity]],
        ],
    ) -> None:
        stream, checked = guarded_stream
        assert checked == []
        if allowed:
            assert len(await stream.to_list()) == 2
            assert len(selects) == 1
        else:
            with pytest.raises(PermissionError, match="Denied"):
                await stream.to_list()
            assert selects == []
        assert checked == [HeroEntity]
