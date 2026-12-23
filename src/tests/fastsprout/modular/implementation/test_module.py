"""Module facades expose native action groups and use cases through DI."""

from collections.abc import Callable
from decimal import Decimal
from typing import Protocol

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import Action, Service, action
from fastsprout.core import (
    Actionable,
    ActionGroupable,
    DependencyInjector,
    Depends,
    Schema,
    dataclass,
)
from fastsprout.modular import Facade, Facadeable, Module, Moduleable

__all__ = [
    "PrepareQuoteable",
    "PricingService",
    "PricingServiceable",
    "Public",
    "Quote",
    "QuoteRequest",
    "Settings",
    "configure",
]


@dataclass(frozen=True, kw_only=True)
class QuoteRequest(Schema):
    quantity: int
    budget: Decimal


@dataclass(frozen=True, kw_only=True)
class Quote(Schema):
    total: Decimal


class Settings(BaseSettings):
    unit_price: Decimal = Decimal("12.50")


class RequiredSettings(BaseSettings):
    tenant_id: int
    namespace: str


class PricingServiceable(ActionGroupable, Protocol):
    async def calculate(self, payload: QuoteRequest, /) -> Quote: ...


class PrepareQuoteable(Actionable[QuoteRequest, Quote], Protocol):
    pass


class PricingService(Service):
    def __init__(self, settings: Settings = Depends()) -> None:
        super().__init__()
        self.settings = settings

    @action
    async def calculate(self, payload: QuoteRequest, /) -> Quote:
        return Quote(total=self.settings.unit_price * payload.quantity)


class PrepareQuote(Action[QuoteRequest, Quote]):
    def __init__(self, pricing: PricingServiceable = Depends()) -> None:
        super().__init__()
        self.pricing = pricing

    async def __call__(self, payload: QuoteRequest, /) -> Quote:
        quote = await self.pricing.calculate(payload)
        if quote.total > payload.budget:
            raise ValueError("Quote exceeds the budget")
        return quote


class Public(Facade):
    """Public pricing service and quote preparation use case."""

    def __init__(
        self,
        pricing: PricingServiceable = Depends(),
        prepare_quote: PrepareQuoteable = Depends(),
    ) -> None:
        self.pricing = pricing
        self.prepare_quote = prepare_quote


class IndependentFacade:
    @classmethod
    def __help__(cls) -> str:
        return "Independent public API."


@dataclass(frozen=True, kw_only=True)
class IndependentModule:
    facade: type[IndependentFacade]
    settings: Settings | None = None
    configure: Callable[[DependencyInjector], None] | None = None

    def __help__(self) -> str:
        return self.facade.__help__()


def configure(dependencies: DependencyInjector) -> None:
    dependencies.dependency_providers[PricingServiceable] = PricingService
    dependencies.dependency_providers[PrepareQuoteable] = PrepareQuote


@pytest.fixture
def injector() -> DependencyInjector:
    dependencies = DependencyInjector()
    configure(dependencies)
    return dependencies


def create_public(module: Moduleable[Public, Settings]) -> Public:
    settings = module.settings
    assert settings is not None
    dependencies = DependencyInjector()
    dependencies.dependency_providers[Settings] = lambda: settings
    if module.configure is not None:
        module.configure(dependencies)
    return dependencies(module.facade)()


async def test_facade_resolves_locally_declared_group() -> None:
    # given
    class LocalPricing:
        pass

    class Catalog(Facade):
        pricing: LocalPricing

    # when
    async with Module(Catalog) as catalog:
        # then
        assert isinstance(catalog.pricing, LocalPricing)


class TestModuleDeclaration:
    def test_declaration_keeps_explicit_settings(self) -> None:
        # given
        settings = RequiredSettings(tenant_id=42, namespace="catalog")

        # when
        declaration = Module(Public, settings)

        # then
        assert declaration.facade is Public
        assert declaration.settings is settings
        assert declaration.settings is not None
        assert declaration.settings.tenant_id == 42
        assert declaration.settings.namespace == "catalog"

    async def test_independent_declarations_keep_their_own_settings(
        self,
    ) -> None:
        # given
        first_settings = Settings(unit_price=Decimal("7.25"))
        second_settings = Settings(unit_price=Decimal("8.50"))
        request = QuoteRequest(quantity=2, budget=Decimal("40"))

        # when
        first = Module(Public, first_settings, configure=configure)
        second = Module(Public, second_settings, configure=configure)
        first_public = create_public(first)
        second_public = create_public(second)
        first_quote = await first_public.prepare_quote(request)
        second_quote = await second_public.prepare_quote(request)

        # then
        assert first.settings is first_settings
        assert second.settings is second_settings
        assert first.settings is not second.settings
        assert first_quote.total == Decimal("14.50")
        assert second_quote.total == Decimal("17.00")

    def test_declaration_does_not_construct_settings(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        monkeypatch.setenv("UNIT_PRICE", "not-a-price")

        def fail_if_called(dependencies: DependencyInjector) -> None:
            raise AssertionError("Declaration must not configure dependencies")

        # when
        declaration = Module(Public, configure=fail_if_called)
        explicit_none = Module(Public, None)
        description = declaration.__help__()

        # then
        assert declaration.facade is Public
        assert declaration.settings is None
        assert explicit_none.settings is None
        assert declaration.configure is fail_if_called
        assert explicit_none.configure is None
        assert "QuoteRequest" in description
        assert "Quote" in description
        assert "Public pricing service" in description

    async def test_native_group_and_use_case(self) -> None:
        # given
        declaration: Moduleable[Public, Settings] = Module(
            Public, Settings(), configure=configure
        )
        request = QuoteRequest(quantity=3, budget=Decimal("40"))

        # when
        public = create_public(declaration)
        calculated = await public.pricing.calculate(request)
        prepared = await public.prepare_quote(request)

        # then
        assert calculated == prepared == Quote(total=Decimal("37.50"))
        assert isinstance(public.prepare_quote, PrepareQuote)
        assert public.prepare_quote.pricing is public.pricing

    async def test_use_case_preserves_public_error(
        self, injector: DependencyInjector
    ) -> None:
        # given
        public = injector(Public)()
        request = QuoteRequest(quantity=3, budget=Decimal("30"))

        # when
        with pytest.raises(ValueError, match="exceeds the budget"):
            await public.prepare_quote(request)

        # then
        assert await public.pricing.calculate(request) == Quote(
            total=Decimal("37.50")
        )

    def test_structural_contracts_need_no_framework_base(self) -> None:
        # given
        declaration: Moduleable[IndependentFacade, Settings] = (
            IndependentModule(facade=IndependentFacade)
        )
        public: Facadeable = declaration.facade()

        # when
        description = declaration.__help__()

        # then
        assert description == public.__help__() == "Independent public API."
        assert not isinstance(public, Facade)
        assert not isinstance(declaration, Module)


async def test_falsy_provider_receives_module_settings() -> None:
    # given
    class Provider:
        def __bool__(self) -> bool:
            return False

        def __call__(self, settings: Settings = Depends()) -> Decimal:
            return settings.unit_price

    provider = Provider()

    class PriceFacade(Facade):
        def __init__(self, price: Decimal = Depends(provider)) -> None:
            self.price = price

    # when
    async with Module(PriceFacade, Settings(unit_price=Decimal("7"))) as facade:
        value = facade.price

    # then
    assert value == Decimal("7")
