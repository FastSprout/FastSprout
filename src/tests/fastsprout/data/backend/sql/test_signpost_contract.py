"""SQL queries use the same entity signpost contract as DataR."""

import asyncio
from contextvars import ContextVar

import pytest
from sqlalchemy.sql import Select

from fastsprout.core import FastSproutError
from fastsprout.data import DataR
from fastsprout.data.backend.sql import SQLQuery, SQLSignpost
from fastsprout.testing.data import TestSQLite

from .base_test_joined_query import QueryTeamEntity
from .conftest import HeroEntity
from .test_source import CRM, ERP, CRMModelEntity


def test_query_uses_entity_signpost_contract(
    sql_signpost: SQLSignpost, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    previous = SQLSignpost(sql_signpost.factory)
    monkeypatch.setattr(HeroEntity, "__signpost__", previous, raising=False)
    monkeypatch.setattr(
        HeroEntity, "signpost", classmethod(lambda cls: sql_signpost)
    )

    # when
    statement = SQLQuery(HeroEntity, source=sql_signpost).build()

    # then
    assert isinstance(statement, Select)


def test_join_uses_each_entity_signpost_contract(
    sql_signpost: SQLSignpost, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    for entity in (HeroEntity, QueryTeamEntity):
        monkeypatch.setattr(
            entity,
            "__signpost__",
            SQLSignpost(sql_signpost.factory),
            raising=False,
        )
        monkeypatch.setattr(
            entity, "signpost", classmethod(lambda cls: sql_signpost)
        )

    # when
    statement = (
        SQLQuery(HeroEntity, source=sql_signpost)
        .join(QueryTeamEntity, HeroEntity.age == QueryTeamEntity.id)
        .build()
    )

    # then
    assert " JOIN " in str(statement)


def test_query_rejects_an_incompatible_resolved_signpost(
    sql_signpost: SQLSignpost, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    monkeypatch.setattr(
        CRMModelEntity, "__signpost__", CRM(sql_signpost.factory), raising=False
    )
    monkeypatch.setattr(
        CRMModelEntity,
        "signpost",
        classmethod(lambda cls: ERP(sql_signpost.factory)),
    )

    # when
    with pytest.raises(
        TypeError, match="__signpost__ must be an instance of CRM"
    ) as failure:
        SQLQuery(CRMModelEntity).build()

    # then
    assert isinstance(failure.value, FastSproutError)


def test_join_rejects_different_resolved_signposts(
    sql_signpost: SQLSignpost, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    other = SQLSignpost(sql_signpost.factory)
    for entity in (HeroEntity, QueryTeamEntity):
        monkeypatch.setattr(entity, "__signpost__", sql_signpost, raising=False)
    monkeypatch.setattr(
        HeroEntity, "signpost", classmethod(lambda cls: sql_signpost)
    )
    monkeypatch.setattr(
        QueryTeamEntity, "signpost", classmethod(lambda cls: other)
    )

    # when
    with pytest.raises(TypeError, match="one shared signpost") as failure:
        SQLQuery(HeroEntity).join(
            QueryTeamEntity, HeroEntity.age == QueryTeamEntity.id
        )

    # then
    assert isinstance(failure.value, FastSproutError)


def test_pinned_source_is_validated_without_a_class_binding(
    sql_signpost: SQLSignpost, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    source = ERP(sql_signpost.factory)
    monkeypatch.setattr(
        CRMModelEntity, "signpost", classmethod(lambda cls: source)
    )

    # when
    with pytest.raises(
        TypeError, match="__signpost__ must be an instance of CRM"
    ) as failure:
        SQLQuery(CRMModelEntity, source=source).build()

    # then
    assert isinstance(failure.value, FastSproutError)


def test_join_checks_resolved_signposts_again_when_built(
    sql_signpost: SQLSignpost, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    for entity in (HeroEntity, QueryTeamEntity):
        monkeypatch.setattr(entity, "__signpost__", sql_signpost, raising=False)
        monkeypatch.setattr(
            entity, "signpost", classmethod(lambda cls: sql_signpost)
        )
    query = SQLQuery(HeroEntity).join(
        QueryTeamEntity, HeroEntity.age == QueryTeamEntity.id
    )
    other = SQLSignpost(sql_signpost.factory)
    monkeypatch.setattr(
        QueryTeamEntity, "signpost", classmethod(lambda cls: other)
    )

    # when
    with pytest.raises(TypeError, match="one shared signpost") as failure:
        query.build()

    # then
    assert isinstance(failure.value, FastSproutError)


async def test_context_sources_route_concurrent_joined_queries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    current: ContextVar[SQLSignpost] = ContextVar("current_sql_source")
    async with (
        TestSQLite(HeroEntity, QueryTeamEntity) as first,
        TestSQLite(HeroEntity, QueryTeamEntity) as second,
    ):
        for database, name in ((first, "first"), (second, "second")):
            async with database.session.begin() as session:
                session.add(HeroEntity(id=1, name=name, age=1))
                session.add(QueryTeamEntity(id=1, country_id=1))
        for entity in (HeroEntity, QueryTeamEntity):
            monkeypatch.setattr(
                entity, "signpost", classmethod(lambda cls: current.get())
            )

        async def read(source: SQLSignpost) -> str:
            current.set(source)
            query = SQLQuery(HeroEntity, source=source).join(
                QueryTeamEntity, HeroEntity.age == QueryTeamEntity.id
            )
            async with DataR() as datar:
                rows = await datar.stream(query).to_list()
            return rows[0][0].name

        # when
        names = await asyncio.gather(
            read(first.signpost), read(second.signpost)
        )

    # then
    assert names == ["first", "second"]
