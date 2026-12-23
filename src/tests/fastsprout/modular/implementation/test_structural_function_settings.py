"""Structural instance action fields retain their module lifecycle."""

import asyncio
from collections.abc import Awaitable, Callable

import pytest

from fastsprout.actions import action
from fastsprout.core import Depends, FastSproutError
from fastsprout.modular import Facade, Module

from .test_facade_function_settings import Settings, read_label


class InstanceCatalog:
    label: Callable[[], Awaitable[str]]

    def __init__(self) -> None:
        self.label = read_label

    @classmethod
    def __help__(cls) -> str:
        return "Catalog"


async def test_structural_instance_function_uses_its_module() -> None:
    # given
    class OrdersContract(InstanceCatalog):
        pass

    # when
    async with (
        Module(InstanceCatalog, Settings(label="catalog")) as catalog,
        Module(OrdersContract, Settings(label="orders")) as orders,
    ):
        saved = catalog.label
        results = await asyncio.gather(saved(), orders.label())

        class Foreign(Facade):
            label: Callable[[], Awaitable[str]] = saved

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Foreign):
                pytest.fail("A foreign action was re-exported")

    # then
    assert results == ["catalog", "orders"]
    with pytest.raises(FastSproutError, match="activation is closed"):
        await saved()


async def test_slotted_structural_function_field_needs_no_weakref() -> None:
    # given
    class CatalogContract:
        __slots__ = ("label",)
        label: Callable[[], Awaitable[str]]

        def __init__(self) -> None:
            self.label = read_label

        @classmethod
        def __help__(cls) -> str:
            return "Catalog"

    # when
    async with Module(CatalogContract, Settings(label="slotted")) as catalog:
        saved = catalog.label
        result = await saved()

    # then
    assert result == "slotted"
    with pytest.raises(FastSproutError, match="activation is closed"):
        await saved()


async def test_structural_instance_action_can_be_used_as_dependency() -> None:
    # given
    settings = Settings(label="catalog")

    # when
    async with Module(InstanceCatalog, settings) as catalog:
        upstream: str = Depends(catalog.label)

        @action
        async def quote(
            label: str = upstream, settings: Settings = Depends()
        ) -> tuple[str, str]:
            return label, settings.label

        class Consumer(Facade):
            label: Callable[[], Awaitable[tuple[str, str]]] = quote

        async with Module(Consumer, Settings(label="consumer")) as consumer:
            result = await consumer.label()

    # then
    assert result == ("catalog", "consumer")


@pytest.mark.parametrize("error_type", [AttributeError, TypeError])
async def test_read_only_structural_function_field_reports_error(
    error_type: type[AttributeError] | type[TypeError],
) -> None:
    # given
    class ReadOnly:
        __slots__ = ("__weakref__", "label")
        label: Callable[[], Awaitable[str]]

        def __init__(self) -> None:
            object.__setattr__(self, "label", read_label)

        def __setattr__(self, name: str, value: object) -> None:
            raise error_type(name)

        @classmethod
        def __help__(cls) -> str:
            return "Read-only contract"

    # when
    with pytest.raises(FastSproutError) as error:
        async with Module(ReadOnly, Settings(label="catalog")):
            pytest.fail("Read-only fields cannot be bound")

    # then
    assert "ReadOnly.label" in str(error.value)
