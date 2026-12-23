"""Module services receive a managed data router without manual wiring."""

from collections.abc import AsyncIterator

import pytest

from fastsprout.actions import DataS, Service, action
from fastsprout.core import (
    DependencyInjector,
    Depends,
    FastSproutError,
    Field,
    ReadField,
)
from fastsprout.data import DataR
from fastsprout.data.backend.sql import SQLEntity, SQLField
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite


class DefaultDataRItemEntity(SQLEntity[int]):
    id: ReadField[int] = SQLField(primary_key=True)
    title: Field[str]


class ItemsService(DataS[DefaultDataRItemEntity]): ...


class FailingService(Service):
    @action
    async def write_and_fail(self, datar: DataR = Depends()) -> None:
        await datar.ability(DefaultDataRItemEntity).create(
            DefaultDataRItemEntity(id=1, title="discard")
        )
        raise FastSproutError("abort")

    @action
    async def write_via_datas_and_fail(self) -> None:
        await ItemsService().create(
            DefaultDataRItemEntity(id=1, title="discard")
        )
        raise FastSproutError("abort")


class Catalog(Facade):
    items: ItemsService
    failing: FailingService


async def test_datas_automatically_opens_and_commits_a_router() -> None:
    # given
    async with TestSQLite(DefaultDataRItemEntity), Module(Catalog) as catalog:
        # when
        await catalog.items.create(DefaultDataRItemEntity(id=1, title="one"))
        found = await catalog.items.get(1)

        # then
        assert found is not None
        assert found.title == "one"


async def test_service_automatically_rolls_back_a_failed_action() -> None:
    # given
    async with TestSQLite(DefaultDataRItemEntity), Module(Catalog) as catalog:
        # when
        with pytest.raises(FastSproutError, match="abort"):
            await catalog.failing.write_and_fail()
        found = await catalog.items.get(1)

        # then
        assert found is None


async def test_nested_datas_rolls_back_with_outer_action() -> None:
    # given
    async with TestSQLite(DefaultDataRItemEntity), Module(Catalog) as catalog:
        # when
        with pytest.raises(FastSproutError, match="abort"):
            await catalog.failing.write_via_datas_and_fail()
        found = await catalog.items.get(1)

        # then
        assert found is None


async def test_datas_stream_retains_its_automatic_router() -> None:
    # given
    async with TestSQLite(DefaultDataRItemEntity), Module(Catalog) as catalog:
        await catalog.items.create(DefaultDataRItemEntity(id=1, title="one"))

        # when
        rows = await catalog.items.stream(
            DefaultDataRItemEntity.id.eq(1)
        ).to_list()

        # then
        assert [row.title for row in rows] == ["one"]


async def test_datas_uses_automatic_router_without_module_activation() -> None:
    # given
    async with TestSQLite(DefaultDataRItemEntity):
        service = ItemsService()

        # when
        await service.create(DefaultDataRItemEntity(id=1, title="one"))
        found = await service.get(1)

        # then
        assert found is not None
        assert found.title == "one"


async def test_explicit_datar_provider_still_takes_precedence() -> None:
    # given
    events: list[str] = []

    async def provider() -> AsyncIterator[DataR]:
        async with DataR() as datar:
            events.append("open")
            try:
                yield datar
            finally:
                events.append("close")

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[DataR] = provider

    async with (
        TestSQLite(DefaultDataRItemEntity),
        Module(Catalog, configure=configure) as catalog,
    ):
        # when
        await catalog.items.create(DefaultDataRItemEntity(id=1, title="one"))

        # then
        assert events == ["open", "close"]
