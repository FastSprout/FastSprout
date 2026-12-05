"""A facade method resolves settings from its own activation."""

import asyncio
from functools import partial

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import Depends, FastSproutError
from fastsprout.modular import Facade, Facadeable, Module, Moduleable


class Settings(BaseSettings):
    label: str


def module_label(settings: Settings = Depends()) -> str:
    return settings.label


class Catalog(Facade):
    @action
    async def price(self, label: str = Depends(module_label)) -> str:
        await asyncio.sleep(0)
        return label


class Orders(Facade):
    @action
    async def quote(
        self, catalog: Catalog, settings: Settings = Depends()
    ) -> tuple[str, str]:
        return settings.label, await catalog.price()


class StructuralBase:
    @action
    async def price(self, label: str = Depends(module_label)) -> str:
        return label


class StructuralCatalog(StructuralBase):
    __slots__ = ()

    @classmethod
    def __help__(cls) -> str:
        return "Structural catalog"


@action
class StructuralGroupCatalog:
    @classmethod
    def __help__(cls) -> str:
        return "Structural action group"

    async def price(self, label: str = Depends(module_label)) -> str:
        return label


async def test_nested_and_concurrent_facade_methods_use_owned_settings() -> (
    None
):
    async with (
        Module(Catalog, Settings(label="catalog")) as catalog,
        Module(Orders, Settings(label="orders")) as orders,
    ):
        saved = catalog.price
        price, quote = await asyncio.gather(saved(), orders.quote(catalog))
        assert price == "catalog"
        assert quote == ("orders", "catalog")

    with pytest.raises(FastSproutError, match="activation is closed"):
        await saved()


@pytest.mark.parametrize(
    "facade_type", [Catalog, StructuralCatalog, StructuralGroupCatalog]
)
async def test_two_boot_hosts_keep_distinct_facade_method_settings(
    facade_type: type[Catalog]
    | type[StructuralCatalog]
    | type[StructuralGroupCatalog],
) -> None:
    both_ready = asyncio.Event()
    results: list[str] = []
    waiting = 0

    class Adapter:
        def __init__(self, label: str) -> None:
            self.modules: tuple[Moduleable[Facadeable, BaseSettings], ...] = (
                Module(facade_type, Settings(label=label)),
            )

        def include(
            self, *modules: Moduleable[Facadeable, BaseSettings]
        ) -> None:
            self.modules += modules

        async def __call__(self, host: Hostable) -> None:
            nonlocal waiting
            waiting += 1
            if waiting == 2:
                both_ready.set()
            await both_ready.wait()
            results.append(await host.get(facade_type).price())

    async with asyncio.timeout(2):
        await asyncio.gather(Boot(Adapter("a")).run(), Boot(Adapter("b")).run())

    assert sorted(results) == ["a", "b"]


@pytest.mark.parametrize("wrapped", [False, True])
async def test_bound_facade_method_can_be_injected_in_another_module(
    wrapped: bool,
) -> None:
    async with Module(Catalog, Settings(label="catalog")) as catalog:
        method = catalog.price
        upstream: str = Depends(partial(method) if wrapped else method)

        class Consumer(Facade):
            @action
            async def quote(
                self,
                label: str = upstream,
                own_label: str = Depends(module_label),
            ) -> tuple[str, str]:
                return own_label, label

        async with Module(Consumer, Settings(label="consumer")) as consumer:
            assert await consumer.quote() == ("consumer", "catalog")


@pytest.mark.parametrize(
    "facade_type", [StructuralCatalog, StructuralGroupCatalog]
)
async def test_structural_facade_uses_activation_without_inheriting_facade(
    facade_type: type[StructuralCatalog] | type[StructuralGroupCatalog],
) -> None:
    async with Module(facade_type, Settings(label="structural")) as facade:
        saved = facade.price
        price: str = Depends(partial(saved))

        class Quote(Facade):
            @action
            async def build(
                self, upstream: str = price, own: str = Depends(module_label)
            ) -> tuple[str, str]:
                return own, upstream

        async with Module(Quote, Settings(label="quote")) as quote:
            assert await quote.build() == ("quote", "structural")
        assert await saved() == "structural"

    with pytest.raises(FastSproutError, match="activation is closed"):
        await saved()


async def test_facade_does_not_run_native_actions_without_ownership() -> None:
    class SlottedSettings(Settings):
        label: str = "default"

    class UnbindableFacade:
        __slots__ = ()

        @classmethod
        def __help__(cls) -> str:
            return "Unbindable facade"

        @action
        async def price(self, settings: SlottedSettings = Depends()) -> str:
            return settings.label

    with pytest.raises(
        FastSproutError, match=r"UnbindableFacade.*cannot expose"
    ):
        async with Module(
            UnbindableFacade, SlottedSettings(label="owned")
        ) as facade:
            result = await facade.price()
            pytest.fail(
                f"An action ran without ownership and returned {result!r}"
            )


async def test_plain_structural_facade_does_not_need_action_ownership() -> None:
    class Plain:
        __slots__ = ()

        @classmethod
        def __help__(cls) -> str:
            return "Plain facade"

    async with Module(Plain) as facade:
        assert type(facade) is Plain
