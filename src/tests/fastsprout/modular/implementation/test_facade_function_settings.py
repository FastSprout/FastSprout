"""One native function can serve independent facade activations."""

import asyncio
from collections.abc import Awaitable, Callable, Iterator
from functools import partial
from inspect import getattr_static

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.core import Depends, FastSproutError
from fastsprout.core.depends.invocation import sync_dependencies
from fastsprout.interfaces.common import (
    Binding,
    bindings,
    declare,
    declare_action,
)
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    label: str


@action
async def read_label(settings: Settings = Depends()) -> str:
    await asyncio.sleep(0)
    return settings.label


class Catalog(Facade):
    label: Callable[[], Awaitable[str]]

    def __init__(self) -> None:
        self.label = read_label


class Orders(Facade):
    label: Callable[[], Awaitable[str]] = read_label


async def test_shared_action_uses_settings_of_each_facade() -> None:
    async with (
        Module(Catalog, Settings(label="catalog")) as catalog,
        Module(Orders, Settings(label="orders")) as orders,
    ):
        saved = catalog.label
        assert await asyncio.gather(saved(), orders.label()) == [
            "catalog",
            "orders",
        ]

    with pytest.raises(FastSproutError, match="activation is closed"):
        await saved()


async def test_structural_function_field_keeps_module_ownership() -> None:
    # given
    class CatalogContract:
        label: Callable[[], Awaitable[str]] = read_label

        @classmethod
        def __help__(cls) -> str:
            return "Catalog"

    class OrdersContract:
        label: Callable[[], Awaitable[str]] = read_label

        @classmethod
        def __help__(cls) -> str:
            return "Orders"

    # when
    async with (
        Module(CatalogContract, Settings(label="catalog")) as catalog,
        Module(OrdersContract, Settings(label="orders")) as orders,
    ):
        saved = catalog.label
        results = await asyncio.gather(saved(), orders.label())

        class ForeignContract:
            label: Callable[[], Awaitable[str]] = saved

            @classmethod
            def __help__(cls) -> str:
                return "Foreign"

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(ForeignContract):
                pytest.fail("A foreign action was re-exported")

    # then
    assert results == ["catalog", "orders"]
    with pytest.raises(FastSproutError, match="activation is closed"):
        await saved()

    async with Module(CatalogContract, Settings(label="restarted")) as catalog:
        assert await catalog.label() == "restarted"
        with pytest.raises(FastSproutError, match="activation is closed"):
            await saved()


@action
class LabelsService:
    @action
    async def read(self, settings: Settings = Depends()) -> str:
        return settings.label


class GroupCatalog(Facade):
    label: Callable[[], Awaitable[str]]

    def __init__(self) -> None:
        self.label = LabelsService().read


@pytest.mark.parametrize("facade_type", [Catalog, GroupCatalog])
@pytest.mark.parametrize("wrapped", [False, True])
async def test_bound_action_is_not_a_public_action_of_another_module(
    facade_type: type[Catalog] | type[GroupCatalog],
    wrapped: bool,
) -> None:
    async with Module(facade_type, Settings(label="catalog")) as catalog:
        saved = catalog.label
        alias = partial(saved) if wrapped else saved

        class OrdersAlias(Facade):
            label: Callable[[], Awaitable[str]]

            def __init__(self) -> None:
                self.label = alias

        with pytest.raises(
            FastSproutError, match=r"OrdersAlias\.label.*already owned"
        ):
            async with Module(OrdersAlias):
                pytest.fail("A foreign action was re-exported")

        assert await catalog.label() == "catalog"


async def test_standalone_sync_action_uses_its_facade_module() -> None:
    # given
    def value(settings: Settings = Depends()) -> str:
        return settings.label

    read = declare_action(value, Binding())

    class Catalog(Facade):
        label: Callable[[], str] = read

    class Archive(Catalog):
        pass

    # when
    async with (
        Module(Catalog, Settings(label="catalog")) as catalog,
        Module(Archive, Settings(label="archive")) as archive,
    ):
        saved = catalog.label
        results = saved(), archive.label()

        class Foreign(Facade):
            label: Callable[[], str] = saved

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Foreign):
                pass

    # then
    assert results == ("catalog", "archive")
    with pytest.raises(FastSproutError, match="closed"):
        saved()


async def test_structural_facade_exposes_a_sync_action() -> None:
    # given
    def value(settings: Settings = Depends()) -> str:
        return settings.label

    read = declare_action(value, Binding())

    class Catalog:
        label: Callable[[], str] = read

        @classmethod
        def __help__(cls) -> str:
            return "Catalog"

    # when
    async with Module(Catalog, Settings(label="owned")) as catalog:
        saved = catalog.label
        result = saved()

    # then
    assert result == "owned"
    with pytest.raises(FastSproutError, match="closed"):
        saved()


def test_sync_action_preserves_declarations_and_direct_calls() -> None:
    # given
    def value() -> str:
        return "ok"

    binding = Binding()
    read = declare_action(value, binding)
    read = declare(read, binding)

    class Catalog(Facade):
        label: Callable[[], str] = read

    # when
    result = Catalog().label()
    declarations = tuple(bindings(getattr_static(Catalog, "label")))

    # then
    assert result == "ok"
    assert declarations == (binding, binding)


async def test_sync_action_implemented_in_facade_is_rejected() -> None:
    # given
    def expose(target: Callable[..., str]) -> Callable[..., str]:
        return declare_action(target, Binding())

    class Catalog(Facade):
        @expose
        def label(self) -> str:
            return "invalid"

    # when
    with pytest.raises(FastSproutError) as error:
        async with Module(Catalog):
            pass

    # then
    assert "Catalog.label implements a facade action" in str(error.value)


async def test_sync_action_needs_no_interface_binding() -> None:
    # given
    def value(settings: Settings = Depends()) -> str:
        return settings.label

    read = sync_dependencies(value)

    class Catalog(Facade):
        label: Callable[[], str] = read

    # when
    async with Module(Catalog, Settings(label="owned")) as catalog:
        result = catalog.label()

    # then
    assert result == "owned"


async def test_facade_exposes_a_standalone_sync_generator() -> None:
    # given
    def values(settings: Settings = Depends()) -> Iterator[str]:
        yield settings.label

    stream = declare_action(values, Binding())

    class Catalog(Facade):
        rows: Callable[[], Iterator[str]] = stream

    # when
    async with Module(Catalog, Settings(label="owned")) as catalog:
        saved = catalog.rows
        result = list(saved())

    # then
    assert result == ["owned"]
    with pytest.raises(FastSproutError, match="closed"):
        list(saved())
