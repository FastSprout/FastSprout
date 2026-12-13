"""One native function can serve independent facade activations."""

import asyncio
from collections.abc import Awaitable, Callable
from functools import partial

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.core import Depends, FastSproutError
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


@action
class Labels:
    async def read(self, settings: Settings = Depends()) -> str:
        return settings.label


class GroupCatalog(Facade):
    label: Callable[[], Awaitable[str]]

    def __init__(self) -> None:
        self.label = Labels().read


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
