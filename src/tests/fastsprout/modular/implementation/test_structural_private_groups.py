"""Keep structural facade properties bound to their module."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from fastsprout.actions import action
from fastsprout.core import FastSproutError
from fastsprout.modular import Facade, Module

from .test_native_group_settings import Catalog as PublicCatalog
from .test_native_group_settings import PricingService, Settings

PRIVATE_PRICING = "_pricing"
PRIVATE_SERVICE = "_service"


class Catalog:
    def __init__(self) -> None:
        setattr(self, PRIVATE_PRICING, PricingService())
        self.reads = 0

    def __getattribute__(self, name: str) -> object:
        if name == "__dict__":
            raise AssertionError("Startup must not invoke custom field access")
        return object.__getattribute__(self, name)

    @property
    def pricing(self) -> PricingService:
        self.reads += 1
        return object.__getattribute__(self, PRIVATE_PRICING)

    @classmethod
    def __help__(cls) -> str:
        return "Catalog"


class SlottedCatalog:
    __slots__ = ("_pricing", "_unused", "reads")

    def __init__(self) -> None:
        setattr(self, PRIVATE_PRICING, PricingService())
        self.reads = 0

    def __getattribute__(self, name: str) -> object:
        if name == "_pricing":
            raise AssertionError("Startup must not invoke custom field access")
        return object.__getattribute__(self, name)

    @property
    def pricing(self) -> PricingService:
        self.reads += 1
        return object.__getattribute__(self, "_pricing")

    @classmethod
    def __help__(cls) -> str:
        return "Catalog"


@pytest.mark.parametrize("facade_type", [Catalog, SlottedCatalog])
async def test_cached_group_uses_module_settings_and_closes(
    facade_type: type[Catalog] | type[SlottedCatalog],
) -> None:
    # given
    async with Module(facade_type, Settings(label="catalog")) as catalog:
        assert catalog.reads == 0

        # when
        group = catalog.pricing
        result = await group.price()

    # then
    assert result == "catalog"
    assert catalog.reads == 1
    with pytest.raises(FastSproutError, match="activation is closed"):
        await group.price()


async def test_private_foreign_group_keeps_its_owner() -> None:
    # given
    async with Module(PublicCatalog, Settings(label="owner")) as owner:

        class Consumer:
            def __init__(self) -> None:
                setattr(self, PRIVATE_PRICING, owner.pricing)

            @classmethod
            def __help__(cls) -> str:
                return "Consumer"

        # when
        async with Module(Consumer, Settings(label="consumer")) as consumer:
            pricing = object.__getattribute__(consumer, PRIVATE_PRICING)
            assert isinstance(pricing, PricingService)
            result = await pricing.price()

    # then
    assert result == "owner"


async def test_failed_activation_releases_private_group() -> None:
    # given
    group = PricingService()
    async with Module(PublicCatalog, Settings(label="owner")) as owner:

        class Broken:
            stolen: PricingService

            def __init__(self) -> None:
                setattr(self, PRIVATE_PRICING, group)
                self.stolen = owner.pricing

            @classmethod
            def __help__(cls) -> str:
                return "Broken"

        # when
        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Broken):
                pytest.fail("A group was re-exported")

    class Independent(Facade):
        pricing: PricingService = group

    # then
    async with Module(Independent, Settings(label="independent")) as facade:
        assert await facade.pricing.price() == "independent"


async def test_private_slotted_group_remains_accessible() -> None:
    # given
    @action
    class SlottedService:
        __slots__ = ()

    class Structural:
        def __init__(self) -> None:
            setattr(self, PRIVATE_SERVICE, SlottedService())

        @classmethod
        def __help__(cls) -> str:
            return "Structural"

    # when
    async with Module(Structural) as facade:
        service: object = getattr(facade, PRIVATE_SERVICE)

    # then
    assert type(service) is SlottedService


async def test_custom_dict_property_is_not_evaluated() -> None:
    # given
    def forbidden(owner: object) -> dict[str, object]:
        del owner
        pytest.fail("Startup must not evaluate properties")

    class Base:
        @classmethod
        def __help__(cls) -> str:
            return "Structural"

    structural = type("Structural", (Base,), {"__dict__": property(forbidden)})

    # when
    async with Module(structural) as facade:
        actual = type(facade)

    # then
    assert actual is structural


def test_concurrent_private_references_keep_one_owner() -> None:
    # given
    group = PricingService()
    constructing, entered, finished = (Barrier(2) for _ in range(3))

    class First:
        def __init__(self) -> None:
            setattr(self, PRIVATE_PRICING, group)
            constructing.wait(timeout=5)

        @classmethod
        def __help__(cls) -> str:
            return "First"

    class Second(First): ...

    async def use(facade_type: type[First], label: str) -> str:
        async with Module(facade_type, Settings(label=label)):
            entered.wait(timeout=5)
            result = await group.price()
            finished.wait(timeout=5)
            return result

    # when
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(asyncio.run, use(First, "first"))
        second = executor.submit(asyncio.run, use(Second, "second"))
        results = (first.result(), second.result())

    # then
    assert results in (("first", "first"), ("second", "second"))
