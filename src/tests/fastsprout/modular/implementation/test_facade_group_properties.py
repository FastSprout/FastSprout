"""A facade can expose a native group through a typed read-only property."""

from __future__ import annotations

import pytest

from fastsprout.core import FastSproutError
from fastsprout.modular import Facade, Module

from .test_native_group_settings import PricingService, Settings


class Catalog(Facade):
    def __init__(self) -> None:
        self.cached_pricing = PricingService()
        self.reads = 0

    @property
    def pricing(self) -> PricingService:
        self.reads += 1
        return self.cached_pricing

    @property
    def title(self) -> str:
        return "Catalog"


class InheritedCatalog(Catalog): ...


@pytest.mark.parametrize("facade_type", [Catalog, InheritedCatalog])
async def test_typed_property_keeps_module_settings_without_eager_read(
    facade_type: type[Catalog],
) -> None:
    async with Module(facade_type, Settings(label="catalog")) as catalog:
        assert catalog.reads == 0
        group = catalog.pricing
        assert type(group) is PricingService
        assert catalog.reads == 1
        assert await group.price() == "catalog"
        assert group is catalog.pricing

    assert catalog.title == "Catalog"
    with pytest.raises(FastSproutError, match="activation is closed"):
        await group.price()


async def test_typed_property_rejects_reexport_when_first_accessed() -> None:
    async with Module(Catalog, Settings(label="catalog")) as catalog:
        owned = catalog.pricing

        class Reexport(Facade):
            @property
            def pricing(self) -> PricingService:
                return owned

        async with Module(Reexport) as consumer:
            with pytest.raises(
                FastSproutError, match=r"Reexport\.pricing.*already owned"
            ):
                _ = consumer.pricing

        assert await owned.price() == "catalog"


async def test_public_group_is_owned_before_a_property_reexports_it() -> None:
    async with Module(Catalog, Settings(label="catalog")) as catalog:

        class Reexport(Facade):
            @property
            def pricing(self) -> PricingService:
                return catalog.cached_pricing

        async with Module(Reexport, Settings(label="consumer")) as consumer:
            with pytest.raises(
                FastSproutError, match=r"Reexport\.pricing.*already owned"
            ):
                _ = consumer.pricing

        assert await catalog.pricing.price() == "catalog"


@pytest.mark.parametrize("access_before_shutdown", [False, True])
async def test_public_group_cannot_escape_a_closed_facade(
    access_before_shutdown: bool,
) -> None:
    async with Module(Catalog, Settings(label="catalog")) as catalog:
        if access_before_shutdown:
            assert await catalog.cached_pricing.price() == "catalog"

    with pytest.raises(FastSproutError, match="activation is closed"):
        _ = catalog.cached_pricing


async def test_typed_property_can_return_a_new_group_each_time() -> None:
    class Factory(Facade):
        @property
        def pricing(self) -> PricingService:
            return PricingService()

    async with Module(Factory, Settings(label="factory")) as facade:
        first, second = facade.pricing, facade.pricing
        assert first is not second
        assert await first.price() == await second.price() == "factory"

    with pytest.raises(FastSproutError, match="activation is closed"):
        await first.price()
