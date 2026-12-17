"""Facade action groups resolve settings from their own activation."""

import asyncio
from collections.abc import AsyncIterator
from functools import partial

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.actions.action import FunctionAction
from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import Depends, FastSproutError
from fastsprout.interfaces.common import Binding, declare_action
from fastsprout.modular import Facade, Facadeable, Module, Moduleable


class Settings(BaseSettings):
    label: str


def module_label(settings: Settings = Depends()) -> str:
    return settings.label


@action
class PricingService:
    @action
    async def price(self, label: str = Depends(module_label)) -> str:
        await asyncio.sleep(0)
        return label


class Catalog(Facade):
    pricing: PricingService


@action
class QuotingService:
    @action
    async def quote(
        self, catalog: Catalog, settings: Settings = Depends()
    ) -> tuple[str, str]:
        return settings.label, await catalog.pricing.price()


class Orders(Facade):
    quoting: QuotingService


class StructuralBase:
    pricing: PricingService

    def __init__(self) -> None:
        self.pricing = PricingService()


class StructuralCatalog(StructuralBase):
    __slots__ = ()

    @classmethod
    def __help__(cls) -> str:
        return "Structural catalog"


@action
class StructuralGroupCatalogService:
    pricing: PricingService

    def __init__(self) -> None:
        self.pricing = PricingService()

    @classmethod
    def __help__(cls) -> str:
        return "Structural action group"


async def test_nested_and_concurrent_facade_methods_use_owned_settings() -> (
    None
):
    async with (
        Module(Catalog, Settings(label="catalog")) as catalog,
        Module(Orders, Settings(label="orders")) as orders,
    ):
        saved = catalog.pricing.price
        price, quote = await asyncio.gather(
            saved(), orders.quoting.quote(catalog)
        )
        assert price == "catalog"
        assert quote == ("orders", "catalog")

    with pytest.raises(FastSproutError, match="activation is closed"):
        await saved()


@pytest.mark.parametrize(
    "facade_type", [Catalog, StructuralCatalog, StructuralGroupCatalogService]
)
async def test_two_boot_hosts_keep_distinct_facade_method_settings(
    facade_type: type[Catalog]
    | type[StructuralCatalog]
    | type[StructuralGroupCatalogService],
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
            results.append(await host.get(facade_type).pricing.price())

    async with asyncio.timeout(2):
        await asyncio.gather(Boot(Adapter("a")).run(), Boot(Adapter("b")).run())

    assert sorted(results) == ["a", "b"]


@pytest.mark.parametrize("wrapped", [False, True])
async def test_bound_facade_method_can_be_injected_in_another_module(
    wrapped: bool,
) -> None:
    async with Module(Catalog, Settings(label="catalog")) as catalog:
        method = catalog.pricing.price
        upstream: str = Depends(partial(method) if wrapped else method)

        @action
        async def quote_action(
            label: str = upstream,
            own_label: str = Depends(module_label),
        ) -> tuple[str, str]:
            return own_label, label

        assert isinstance(quote_action, FunctionAction)

        class Consumer(Facade):
            quote = quote_action

        async with Module(Consumer, Settings(label="consumer")) as consumer:
            assert await consumer.quote() == ("consumer", "catalog")


@pytest.mark.parametrize(
    "facade_type", [StructuralCatalog, StructuralGroupCatalogService]
)
async def test_structural_facade_uses_activation_without_inheriting_facade(
    facade_type: type[StructuralCatalog] | type[StructuralGroupCatalogService],
) -> None:
    async with Module(facade_type, Settings(label="structural")) as facade:
        saved = facade.pricing.price
        price: str = Depends(partial(saved))

        @action
        async def build_action(
            upstream: str = price, own: str = Depends(module_label)
        ) -> tuple[str, str]:
            return own, upstream

        assert isinstance(build_action, FunctionAction)

        class Quote(Facade):
            build = build_action

        async with Module(Quote, Settings(label="quote")) as quote:
            assert await quote.build() == ("quote", "structural")
        assert await saved() == "structural"

    with pytest.raises(FastSproutError, match="activation is closed"):
        await saved()


async def test_slotted_structural_facade_exposes_an_action_group() -> None:
    class SlottedSettings(Settings):
        label: str = "default"

    @action
    class SlottedPricingService:
        @action
        async def price(self, settings: SlottedSettings = Depends()) -> str:
            return settings.label

    class SlottedFacade:
        __slots__ = ()
        pricing: SlottedPricingService = SlottedPricingService()

        @classmethod
        def __help__(cls) -> str:
            return "Slotted facade"

    async with Module(SlottedFacade, SlottedSettings(label="owned")) as facade:
        assert await facade.pricing.price() == "owned"


async def test_plain_structural_facade_does_not_need_action_ownership() -> None:
    class Plain:
        __slots__ = ()

        @classmethod
        def __help__(cls) -> str:
            return "Plain facade"

    async with Module(Plain) as facade:
        assert type(facade) is Plain


async def test_static_action_uses_its_module_settings() -> None:
    # given
    @action
    class GroupService:
        @action
        @staticmethod
        async def label(settings: Settings = Depends()) -> str:
            return settings.label

    class Catalog(Facade):
        group: GroupService

    class Archive(Catalog):
        pass

    # when
    async with (
        Module(Catalog, Settings(label="first")) as first,
        Module(Archive, Settings(label="second")) as second,
    ):
        results = await first.group.label(), await second.group.label()

    # then
    assert results == ("first", "second")


async def test_facade_exports_declared_method_descriptors() -> None:
    # given
    async def stream(label: str = Depends(module_label)) -> AsyncIterator[str]:
        yield label

    async def label_for(
        cls: type[Facade], label: str = Depends(module_label)
    ) -> str:
        return f"{cls.__name__}:{label}"

    class Public(Facade):
        rows = staticmethod(declare_action(stream, Binding()))
        describe = classmethod(declare_action(label_for, Binding()))

    # when
    async with Module(Public, Settings(label="owned")) as public:
        values = [value async for value in public.rows()]
        description = await public.describe()

    # then
    assert values == ["owned"]
    assert description == "Public:owned"
