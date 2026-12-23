"""Inherited facade annotations must not force property evaluation."""

from functools import cached_property

import pytest

from fastsprout.actions import action
from fastsprout.core import (
    BaseSchema,
    DependencyInjector,
    Depends,
    FastSproutError,
    inject_depends,
)
from fastsprout.modular import Facade, Module

from .test_facade_group_properties import PRIVATE_PRICING, private_pricing
from .test_native_group_settings import PricingService, Settings


class PricingContract:
    pass


class ContextResultSchema(BaseSchema):
    inner: str
    outer: str


class Catalog(Facade, PricingContract):
    def __init__(self) -> None:
        setattr(self, PRIVATE_PRICING, PricingService())
        self.reads = 0

    @property
    def pricing(self) -> PricingService:
        self.reads += 1
        return private_pricing(self)


class CachedCatalog(Facade, PricingContract):
    def __init__(self) -> None:
        self.reads = 0

    @cached_property
    def pricing(self) -> PricingService:
        self.reads += 1
        return PricingService()


@pytest.fixture(autouse=True)
def inherited_annotation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        PricingContract,
        "__annotations__",
        {"pricing": PricingService},
        raising=False,
    )


@pytest.mark.parametrize("facade_type", [Catalog, CachedCatalog])
async def test_inherited_field_annotation_does_not_read_property(
    facade_type: type[Catalog] | type[CachedCatalog],
) -> None:
    # given
    settings = Settings(label="catalog")

    # when
    async with Module(facade_type, settings) as catalog:
        reads_at_start = catalog.reads
        pricing = catalog.pricing
        label = await pricing.price()

        class Other(Facade):
            same: PricingService = pricing

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Other):
                pytest.fail("A foreign group was exposed")

    # then
    assert reads_at_start == 0
    assert label == "catalog"
    with pytest.raises(FastSproutError, match="activation is closed"):
        await pricing.price()


async def test_cached_property_set_before_activation_keeps_identity() -> None:
    # given
    catalog = CachedCatalog()
    pricing = catalog.pricing

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[CachedCatalog] = lambda: catalog

    # when
    async with Module(
        CachedCatalog, Settings(label="catalog"), configure=configure
    ):

        class Other(Facade):
            same: PricingService = pricing

        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(Other):
                pytest.fail("A cached foreign group was exposed")
        same = catalog.pricing is pricing
        result = await catalog.pricing.price()

    # then
    assert catalog.reads == 1
    assert result == "catalog"
    assert same
    with pytest.raises(FastSproutError, match="activation is closed"):
        await pricing.price()


async def test_property_errors_are_not_suppressed() -> None:
    # given
    class Broken(Facade):
        @property
        def title(self) -> str:
            raise FastSproutError("property failed")

    # when
    async with Module(Broken) as facade:
        with pytest.raises(FastSproutError, match="property failed") as failure:
            _ = facade.title

    # then
    assert str(failure.value) == "property failed"


async def test_property_uses_its_module_context_and_restores_the_caller() -> (
    None
):
    # given
    class Inner(Facade):
        @property
        def label(self) -> str:
            settings: Settings = inject_depends.resolve(Depends(), Settings)
            return settings.label

    @action
    async def inspect() -> ContextResultSchema:
        async with Module(Inner, Settings(label="inner")) as inner:
            label = inner.label
        settings: Settings = inject_depends.resolve(Depends(), Settings)
        return ContextResultSchema(inner=label, outer=settings.label)

    class Outer(Facade):
        check = inspect

    # when
    async with Module(Outer, Settings(label="outer")) as outer:
        result = await outer.check()

    # then
    assert result.inner == "inner"
    assert result.outer == "outer"


@pytest.mark.parametrize("field", ["label", "cached_label"])
async def test_closed_property_cannot_borrow_another_module_context(
    field: str,
) -> None:
    # given
    class Inner(Facade):
        @property
        def title(self) -> str:
            return "Inner"

        @property
        def label(self) -> str:
            settings: Settings = inject_depends.resolve(Depends(), Settings)
            return settings.label

        @cached_property
        def cached_label(self) -> str:
            settings: Settings = inject_depends.resolve(Depends(), Settings)
            return settings.label

    async with Module(Inner, Settings(label="inner")) as inner:
        pass

    @action
    async def inspect() -> ContextResultSchema:
        with pytest.raises(FastSproutError, match="activation is closed"):
            getattr(inner, field)
        settings: Settings = inject_depends.resolve(Depends(), Settings)
        return ContextResultSchema(inner=inner.title, outer=settings.label)

    class Outer(Facade):
        check = inspect

    # when
    async with Module(Outer, Settings(label="outer")) as outer:
        result = await outer.check()

    # then
    assert result.outer == "outer"
    assert result.inner == "Inner"


async def test_descriptor_lookup_reflects_class_changes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    class Base(Facade):
        @property
        def title(self) -> str:
            return "base"

    class Derived(Base):
        pass

    def label(facade: Derived) -> str:
        settings: Settings = inject_depends.resolve(Depends(), Settings)
        return settings.label

    # when
    async with Module(Derived, Settings(label="module")) as facade:
        inherited = facade.title
        monkeypatch.setattr(Derived, "title", "")
        shadowed = facade.title
        monkeypatch.setattr(Derived, "title", property(label))
        replaced = facade.title

    # then
    assert (inherited, shadowed, replaced) == ("base", "", "module")


async def test_descriptor_lookup_does_not_invoke_metaclass_hooks() -> None:
    # given
    class Meta(type):
        def __getattribute__(cls, name: str) -> object:
            if name == "title":
                raise AssertionError("Metaclass hook was called")
            return super().__getattribute__(name)

    class Custom(Facade, metaclass=Meta):
        @property
        def title(self) -> str:
            settings: Settings = inject_depends.resolve(Depends(), Settings)
            return settings.label

    # when
    async with Module(Custom, Settings(label="module")) as facade:
        value = facade.title

    # then
    assert value == "module"
