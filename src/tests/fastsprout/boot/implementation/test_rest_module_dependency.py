"""REST exposes only selected modules, including when they have dependencies."""

import asyncio
from pathlib import Path
from textwrap import dedent

import pytest

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.common import Network
from fastsprout.interfaces.rest import REST
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestREST

from .conftest import load_installed_module


async def test_rest_uses_dependency_without_exposing_its_routes(
    installed_modules: Path,
) -> None:
    # given
    (installed_modules / "example_a.py").write_text(
        dedent("""\
            from pydantic_settings import BaseSettings
            from fastsprout.actions import Service
            from fastsprout.core import BaseSchema, Depends
            from fastsprout.interfaces.rest import rest
            from fastsprout.modular import Facade, Module

            class PriceSchema(BaseSchema):
                amount: int

            class Settings(BaseSettings):
                amount: int = 12

            class PricesService(Service):
                @rest.query
                async def price(self, settings: Settings = Depends()) -> PriceSchema:
                    return PriceSchema(amount=settings.amount)

            class Public(Facade):
                prices: PricesService = Depends()

            module = Module(Public)
            """)
    )
    (installed_modules / "example_b.py").write_text(
        dedent("""\
            from fastsprout.core import BaseSchema, Depends
            from fastsprout.interfaces.rest import rest
            from fastsprout.modular import Facade, Module
            from example_a import Public as Catalog

            class QuoteSchema(BaseSchema):
                amount: int

            class Public(Facade): ...

            @rest.query
            async def quote(catalog: Catalog = Depends()) -> QuoteSchema:
                return QuoteSchema(amount=(await catalog.prices.price()).amount)

            module = Module(Public)
            """)
    )
    consumer = load_installed_module("example_b")
    api = REST()
    api.include(consumer.module)

    # when
    async with TestREST(api.asgi(Boot(api))) as client:
        quote = await client.get("/api/example-b/v1/quote")
        hidden = await client.get("/api/example-a/v1/prices")
        paths = (await client.get("/api/example-b/v1/openapi.json")).json()[
            "paths"
        ]
    catalog_api = REST()
    catalog_api.include(load_installed_module("example_a").module)
    async with TestREST(catalog_api.asgi(Boot(catalog_api))) as client:
        visible = await client.get("/api/example-a/v1/prices")

    # then
    assert quote.status_code == 200
    assert quote.json() == {"amount": 12}
    assert hidden.status_code == 404
    assert set(paths) == {"/quote"}
    assert visible.status_code == 200
    assert visible.json() == {"amount": 12}

    catalog = load_installed_module("example_a")
    network = Network(REST())
    boot = Boot(
        network,
        modules=(consumer.module,),
        internal=(Module(catalog.Public, catalog.Settings(amount=7)),),
    )
    async with TestREST(network.asgi(boot)) as client:
        assert (await client.get("/api/example-b/v1/quote")).json() == {
            "amount": 7
        }
        assert (await client.get("/api/example-a/v1/prices")).status_code == 404

    async def configured_quote(amount: int) -> int:
        rest = REST()
        rest.include(consumer.module)
        dependency = Module(catalog.Public, catalog.Settings(amount=amount))
        async with TestREST(
            rest.asgi(Boot(rest, modules=(dependency,)))
        ) as client:
            response = await client.get("/api/example-b/v1/quote")
            assert (
                await client.get("/api/example-a/v1/prices")
            ).status_code == 404
            return response.json()["amount"]

    assert await asyncio.gather(configured_quote(5), configured_quote(9)) == [
        5,
        9,
    ]


async def test_unused_internal_module_is_rejected(
    installed_modules: Path,
) -> None:
    with pytest.raises(FastSproutError, match="Unused internal module"):
        await Boot(modules=(load_installed_module("example_a").module,)).run()
