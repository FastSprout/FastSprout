"""A facade can expose a native group through a typed read-only property."""

from __future__ import annotations

from contextlib import nullcontext

import pytest

from fastsprout.actions import action
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends.providers import use_group_provider
from fastsprout.modular import Facade, Module

from .test_native_group_settings import PricingService, Settings

PRIVATE_PRICING = "_pricing"
PRIVATE_SERVICE = "_service"


def private_pricing(owner: object) -> PricingService:
    value: object = getattr(owner, PRIVATE_PRICING)
    assert isinstance(value, PricingService)
    return value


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


async def test_private_group_added_later_uses_module_settings() -> None:
    # given
    class LateGroup(Facade):
        @property
        def pricing(self) -> PricingService:
            return private_pricing(self)

    # when
    async with Module(LateGroup, Settings(label="late")) as facade:
        setattr(facade, PRIVATE_PRICING, PricingService())
        group = facade.pricing
        result = await group.price()

    # then
    assert result == "late"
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


@pytest.mark.parametrize("nested", [False, True])
async def test_private_group_cannot_be_reexported(nested: bool) -> None:
    # given
    class PrivateCatalog(Facade):
        def __init__(self) -> None:
            setattr(self, PRIVATE_PRICING, PricingService())

    async with Module(PrivateCatalog, Settings(label="catalog")) as catalog:

        class Consumer(Facade):
            @property
            def pricing(self) -> PricingService:
                return private_pricing(catalog)

        async with Module(Consumer, Settings(label="consumer")) as consumer:
            # when
            context = use_group_provider(catalog) if nested else nullcontext()
            with context, pytest.raises(FastSproutError, match="already owned"):
                _ = consumer.pricing

        # then
        assert await private_pricing(catalog).price() == "catalog"


async def test_private_reference_keeps_foreign_group_owner() -> None:
    # given
    async with Module(Catalog, Settings(label="catalog")) as catalog:

        class Consumer(Facade):
            def __init__(self) -> None:
                setattr(self, PRIVATE_PRICING, catalog.pricing)

        # when
        async with Module(Consumer, Settings(label="consumer")) as consumer:
            result = await private_pricing(consumer).price()

    # then
    assert result == "catalog"


async def test_private_group_is_owned_before_its_first_read() -> None:
    # given
    group = PricingService()

    class Owner(Facade):
        def __init__(self) -> None:
            setattr(self, PRIVATE_PRICING, group)
            self.reads = 0

        @property
        def pricing(self) -> PricingService:
            self.reads += 1
            return private_pricing(self)

    class Consumer(Facade):
        pricing: PricingService = group

    # when
    async with Module(Owner, Settings(label="owner")) as owner:
        assert owner.reads == 0
        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Consumer, Settings(label="consumer")):
                pytest.fail("A private group was re-exported")
        result = await owner.pricing.price()

    # then
    assert result == "owner"


async def test_unread_private_group_cannot_run_after_shutdown() -> None:
    # given
    group = PricingService()

    class Owner(Facade):
        def __init__(self) -> None:
            setattr(self, PRIVATE_PRICING, group)

    # when
    async with Module(Owner, Settings(label="owner")):
        pass

    # then
    with pytest.raises(FastSproutError, match="activation is closed"):
        await group.price()


async def test_failed_facade_activation_releases_private_group() -> None:
    # given
    group = PricingService()
    async with Module(Catalog, Settings(label="owner")) as owner:

        class Broken(Facade):
            stolen: PricingService

            def __init__(self) -> None:
                setattr(self, PRIVATE_PRICING, group)
                self.stolen = owner.cached_pricing

        # when
        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Broken):
                pytest.fail("A group was re-exported")

    class Independent(Facade):
        pricing: PricingService = group

    # then
    async with Module(Independent, Settings(label="independent")) as facade:
        assert await facade.pricing.price() == "independent"


async def test_private_group_can_be_read_before_activation() -> None:
    # given
    class PrivateCatalog(Facade):
        def __init__(self) -> None:
            setattr(self, PRIVATE_PRICING, PricingService())

    catalog = PrivateCatalog()
    group = private_pricing(catalog)

    # when
    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[PrivateCatalog] = lambda: catalog

    async with Module(
        PrivateCatalog, Settings(label="catalog"), configure=configure
    ):
        same = group is private_pricing(catalog)
        result = await private_pricing(catalog).price()

    # then
    assert same
    assert result == "catalog"


async def test_private_slotted_group_can_be_read_without_exposing_it() -> None:
    # given
    @action
    class SlottedService:
        __slots__ = ()

    class CatalogWithPrivateGroup(Facade):
        def __init__(self) -> None:
            setattr(self, PRIVATE_SERVICE, SlottedService())

    # when
    async with Module(CatalogWithPrivateGroup) as catalog:
        service: object = getattr(catalog, PRIVATE_SERVICE)

    # then
    assert type(service) is SlottedService
