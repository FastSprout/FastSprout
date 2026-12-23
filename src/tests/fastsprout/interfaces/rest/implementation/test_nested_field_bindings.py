"""Keep enclosing arguments available to nested service dependencies."""

import asyncio
from collections.abc import AsyncIterator, Callable
from inspect import BoundArguments, Signature, signature
from uuid import UUID

import pytest

from fastsprout.actions import action
from fastsprout.core import Depends
from fastsprout.core.depends.errors import DependencyTypeError
from fastsprout.core.depends.invocation_bindings import InvocationBindings
from fastsprout.core.types.protocols.ables import Hashable
from fastsprout.interfaces.rest import rest
from fastsprout.modular import Facade, Module


def audit_dependency(region: str) -> str:
    return region


@action
class PricesService:
    audit: str = Depends(audit_dependency)

    @action
    async def current(self) -> str:
        return self.audit

    @rest.query
    async def stream(self) -> AsyncIterator[str]:
        yield self.audit


@action
async def bridge(prices: PricesService) -> tuple[str, list[str]]:
    return await prices.current(), [item async for item in prices.stream()]


@action
async def outer(prices: PricesService, region: str) -> tuple[str, list[str]]:
    await asyncio.sleep(0)
    return await bridge(prices)


@action
async def overriding_bridge(
    prices: PricesService, region: str
) -> tuple[str, list[str]]:
    return await bridge(prices)


@action
async def overriding_outer(
    prices: PricesService, region: str
) -> tuple[str, list[str]]:
    return await overriding_bridge(prices, "inner")


class Catalog(Facade):
    prices: PricesService
    call = staticmethod(outer)


class ExternalBindings:
    def __init__(self) -> None:
        self.receiver: object | None = None
        self.cache_keys: set[Hashable] = set()

    def bind(self, arguments: BoundArguments) -> None:
        arguments.arguments.setdefault("region", "eu")

    def key[**P, R](
        self, parameters: Signature, provider: Callable[P, R]
    ) -> UUID | None:
        return None


def test_structural_parent_bindings_remain_supported() -> None:
    # given
    parameters = signature(audit_dependency)
    parent = ExternalBindings()
    bindings = InvocationBindings(
        parameters.bind_partial(), audit_dependency, parent
    )
    arguments = parameters.bind_partial()

    # when
    bindings.bind(arguments)

    # then
    assert arguments.arguments["region"] == "eu"


async def test_nested_actions_keep_field_arguments_isolated() -> None:
    # when
    async with Module(Catalog) as catalog:
        results = await asyncio.gather(
            catalog.call(catalog.prices, "eu"),
            catalog.call(catalog.prices, "us"),
        )

    # then
    assert results == [("eu", ["eu"]), ("us", ["us"])]


async def test_nearest_action_argument_takes_precedence() -> None:
    # given
    class Override(Facade):
        prices: PricesService
        call = staticmethod(overriding_outer)

    # when
    async with Module(Override) as catalog:
        result = await catalog.call(catalog.prices, "outer")

    # then
    assert result == ("inner", ["inner"])


async def test_standalone_dependencies_do_not_inherit_arguments() -> None:
    # given
    def audit_dependency(region: str) -> str:
        return region

    @action
    async def inner(value: str = Depends(audit_dependency)) -> str:
        return value

    @action
    async def outer(region: str) -> str:
        return await inner()

    # when
    with pytest.raises(DependencyTypeError, match="region"):
        await outer("eu")


async def test_nested_fields_do_not_inherit_arguments_across_modules() -> None:
    # given
    class Other(Facade):
        call = staticmethod(outer)

    # when
    async with Module(Catalog) as catalog, Module(Other) as other:
        with pytest.raises(DependencyTypeError, match="region"):
            await other.call(catalog.prices, "eu")
