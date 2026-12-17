"""Public native groups keep their identity and owning module scope."""

import asyncio
import sys
from collections.abc import Awaitable, Callable
from functools import partial
from typing import TYPE_CHECKING

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.actions.action import FunctionAction
from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.modular import Facade, Module

if TYPE_CHECKING:
    from collections.abc import Mapping


class Settings(BaseSettings):
    label: str = "default"


@action
async def read_label(settings: Settings = Depends()) -> str:
    return settings.label


assert isinstance(read_label, FunctionAction)


@action
class PricingService:
    function = read_label

    @action
    async def price(self, settings: Settings = Depends()) -> str:
        await asyncio.sleep(0)
        return settings.label


class Catalog(Facade):
    pricing: PricingService

    def __init__(self) -> None:
        self.pricing = PricingService()


@pytest.mark.skipif(sys.version_info < (3, 14), reason="Lazy annotations")
async def test_group_binding_does_not_evaluate_lazy_facade_fields() -> None:
    class LazyCatalog(Catalog):
        contract: Mapping[str, str]

    async with Module(LazyCatalog, Settings(label="catalog")) as catalog:
        assert await catalog.pricing.price() == "catalog"


@action
async def quote(
    catalog: Catalog, pricing: PricingService = Depends()
) -> tuple[str, str]:
    return await catalog.pricing.price(), await pricing.function()


class Orders(Facade):
    pricing: PricingService
    quote: Callable[[Catalog], Awaitable[tuple[str, str]]] = quote

    def __init__(self) -> None:
        self.pricing = PricingService()


async def test_groups_use_own_settings_until_their_module_closes() -> None:
    async with (
        Module(Catalog, Settings(label="catalog")) as catalog,
        Module(Orders, Settings(label="orders")) as orders,
    ):
        pricing = catalog.pricing
        assert type(pricing) is PricingService
        method = pricing.price
        function = pricing.function
        assert await asyncio.gather(
            orders.quote(catalog), method(), function()
        ) == [("catalog", "orders"), "catalog", "catalog"]

    for saved in (method, function, pricing.price):
        with pytest.raises(FastSproutError, match="activation is closed"):
            await saved()


async def test_failed_group_reexport_leaves_original_and_other_groups_usable() -> (
    None
):
    another = PricingService()
    async with Module(Catalog, Settings(label="catalog")) as catalog:

        class Broken(Facade):
            local: PricingService = another
            stolen: PricingService = catalog.pricing

        with pytest.raises(
            FastSproutError, match=r"Broken\.stolen.*already owned"
        ):
            async with Module(Broken):
                pytest.fail("A group was re-exported")

        assert await catalog.pricing.price() == "catalog"

    class Independent(Facade):
        pricing: PricingService = another

    async with Module(
        Independent, Settings(label="independent")
    ) as independent:
        assert await independent.pricing.price() == "independent"


@pytest.mark.parametrize("as_method", [False, True])
@pytest.mark.parametrize("in_constructor", [False, True])
async def test_public_group_cannot_reexport_bound_members(
    as_method: bool, in_constructor: bool
) -> None:
    async with Module(Catalog, Settings(label="catalog")) as catalog:
        stolen = (
            partial(catalog.pricing.price)
            if as_method
            else catalog.pricing.function
        )

        @action
        class QuotesService:
            price = None if in_constructor else stolen

            def __init__(self) -> None:
                if in_constructor:
                    self.price = stolen

            @property
            def descriptor(self) -> str:
                pytest.fail("Activation evaluated an unrelated property")

        class InvalidFacade(Facade):
            quotes: QuotesService

            def __init__(self) -> None:
                self.quotes = QuotesService()

        with pytest.raises(
            FastSproutError,
            match=r"InvalidFacade\.quotes\.price.*already owned",
        ):
            async with Module(InvalidFacade):
                pytest.fail("A group published a foreign action")

        assert await catalog.pricing.price() == "catalog"


@pytest.mark.parametrize("as_dependency", [False, True])
async def test_live_group_alias_rejects_later_foreign_activation(
    as_dependency: bool,
) -> None:
    source = Catalog()

    @action
    class QuotesService:
        read = source.pricing.price

    class Receiving(Facade):
        quotes: QuotesService = QuotesService()

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[Catalog] = lambda: source

    async with Module(Receiving, Settings(label="receiver")) as receiving:
        saved = receiving.quotes.read
        value: str = Depends(partial(saved))

        @action
        async def caller(result: str = value) -> str:
            return result

        call = caller if as_dependency else saved
        assert await call() == "receiver"

        async with Module(
            Catalog, Settings(label="source"), configure=configure
        ):
            with pytest.raises(FastSproutError, match=r"Quotes.*already owned"):
                await call()
            assert await source.pricing.price() == "source"

        with pytest.raises(FastSproutError, match=r"Quotes.*already owned"):
            await call()


async def test_two_groups_in_one_module_can_share_a_bound_action() -> None:
    pricing = PricingService()

    @action
    class QuotesService:
        read = pricing.price

    class Combined(Facade):
        source: PricingService = pricing
        quotes: QuotesService = QuotesService()

    async with Module(Combined, Settings(label="combined")) as combined:
        assert await combined.quotes.read() == "combined"


@pytest.mark.parametrize("attribute", ["alias", "_alias"])
async def test_nested_group_cannot_reexport_an_owned_group(
    attribute: str,
) -> None:
    async with Module(Catalog, Settings(label="catalog")) as catalog:

        @action
        class Quotes(Facade):
            __slots__ = ("_alias", "alias")

            def __init__(self) -> None:
                setattr(self, attribute, catalog.pricing)

            async def price(self) -> str:
                return await self._alias.price()

        class Receiving(Facade):
            __slots__ = ("quotes",)

            quotes: Quotes

            def __init__(self) -> None:
                self.quotes = Quotes()

        if attribute == "alias":
            with pytest.raises(
                FastSproutError,
                match=r"Receiving\.quotes\.alias.*already owned",
            ):
                async with Module(Receiving):
                    pytest.fail("A group published a foreign group")
        else:
            async with Module(Receiving) as receiving:
                assert await receiving.quotes.price() == "catalog"
        assert await catalog.pricing.price() == "catalog"


@pytest.mark.parametrize(
    "error", [ValueError("bad facade field"), asyncio.CancelledError()]
)
async def test_failed_facade_lookup_releases_new_group_bindings(
    error: BaseException,
) -> None:
    # given
    fresh = PricingService()

    class Broken(Facade):
        first: PricingService = fresh
        alias: PricingService = fresh
        second: object

        def __getattribute__(self, name: str) -> object:
            if name == "second":
                raise error
            return super().__getattribute__(name)

    class Valid(Facade):
        first: PricingService = fresh

    # when
    with pytest.raises(type(error)) as caught:
        async with Module(Broken):
            pytest.fail("Broken facade was activated")

    async with Module(Valid, Settings(label="recovered")) as valid:
        recovered = await valid.first.price()

    # then
    assert caught.value is error
    assert recovered == "recovered"
