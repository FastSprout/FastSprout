"""Resolve public facade fields from the module's dependencies."""

from __future__ import annotations

from collections.abc import AsyncIterator
from decimal import Decimal
from typing import TYPE_CHECKING, ClassVar

import pytest

from fastsprout.core import Depends, FastSproutError
from fastsprout.modular import Facade, Module

from .test_module import PricingService, PricingServiceable, Settings, configure

if TYPE_CHECKING:

    class MissingType: ...


class ImplicitCatalog(Facade):
    pricing: PricingServiceable


class ExplicitCatalog(Facade):
    pricing: PricingServiceable = Depends()


@pytest.mark.parametrize("facade_type", [ImplicitCatalog, ExplicitCatalog])
async def test_facade_fields_receive_module_dependencies(
    facade_type: type[ImplicitCatalog] | type[ExplicitCatalog],
) -> None:
    # given
    settings = Settings(unit_price=Decimal("15"))

    # when
    async with Module(facade_type, settings, configure=configure) as catalog:
        # then
        assert isinstance(catalog.pricing, PricingService)
        assert catalog.pricing.settings is settings


async def test_facade_keeps_existing_fields_and_class_variables() -> None:
    # given
    settings = Settings(unit_price=Decimal("20"))
    existing = PricingService(settings)

    class Catalog(Facade):
        pricing: PricingService = existing
        label: ClassVar[str]

    # when
    async with Module(Catalog) as catalog:
        # then
        assert catalog.pricing is existing
        assert not hasattr(catalog, "label")


async def test_facade_field_provider_uses_settings_and_closes() -> None:
    # given
    settings = Settings(unit_price=Decimal("20"))
    closed: list[PricingService] = []

    async def provide(
        value: Settings = Depends(),
    ) -> AsyncIterator[PricingService]:
        service = PricingService(value)
        try:
            yield service
        finally:
            closed.append(service)

    class Catalog(Facade):
        pricing: PricingService = Depends(provide)

    # when
    async with Module(Catalog, settings) as catalog:
        service = catalog.pricing
        assert not closed

    # then
    assert service.settings is settings
    assert closed == [service]


async def test_explicit_field_reports_unresolvable_annotation() -> None:
    # given
    class Catalog(Facade):
        pricing: MissingType = Depends()

    # when
    module = Module(Catalog)

    # then
    with pytest.raises(FastSproutError, match=r"Catalog\.pricing annotation"):
        await module.__aenter__()
