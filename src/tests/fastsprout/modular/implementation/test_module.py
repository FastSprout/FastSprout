"""Module facades expose native action groups and use cases through DI."""

from decimal import Decimal
from typing import Protocol

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import Action, Service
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
    "PricingServiceable",
    "Public",
    "Quote",
    "QuoteRequest",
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


class PricingServiceable(ActionGroupable, Protocol):
    async def calculate(self, payload: QuoteRequest, /) -> Quote: ...


class PrepareQuoteable(Actionable[QuoteRequest, Quote], Protocol):
    pass


class PricingService(Service):
    def __init__(self, settings: Settings = Depends()) -> None:
        super().__init__()
        self.settings = settings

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
    settings: type[Settings]

    def __help__(self) -> str:
        return self.facade.__help__()


@pytest.fixture
def injector() -> DependencyInjector:
    dependencies = DependencyInjector()
    dependencies.dependency_providers[PricingServiceable] = PricingService
    dependencies.dependency_providers[PrepareQuoteable] = PrepareQuote
    return dependencies


class TestModuleDeclaration:
    def test_declaration_does_not_construct_settings(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        monkeypatch.setenv("UNIT_PRICE", "not-a-price")

        # when
        declaration = Module(facade=Public, settings=Settings)
        description = declaration.__help__()

        # then
        assert declaration.facade is Public
        assert declaration.settings is Settings
        assert "QuoteRequest" in description
        assert "Quote" in description
        assert "Public pricing service" in description

    async def test_native_group_and_use_case(
        self, injector: DependencyInjector
    ) -> None:
        # given
        declaration: Moduleable[Public, Settings] = Module(
            facade=Public, settings=Settings
        )
        request = QuoteRequest(quantity=3, budget=Decimal("40"))

        # when
        public = injector(declaration.facade)()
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
            IndependentModule(facade=IndependentFacade, settings=Settings)
        )
        public: Facadeable = declaration.facade()

        # when
        description = declaration.__help__()

        # then
        assert description == public.__help__() == "Independent public API."
        assert not isinstance(public, Facade)
        assert not isinstance(declaration, Module)
