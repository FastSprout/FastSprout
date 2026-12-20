"""REST exposes only selected modules, including when they have dependencies."""

from pathlib import Path
from textwrap import dedent

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest
from fastsprout.testing.interfaces import TestRest

from .conftest import load_installed_module


async def test_rest_uses_dependency_without_exposing_its_routes(
    installed_modules: Path,
) -> None:
    # given
    (installed_modules / "example_a.py").write_text(
        dedent("""\
            from fastsprout.actions import Service
            from fastsprout.core import BaseSchema, Depends
            from fastsprout.interfaces.rest import rest
            from fastsprout.modular import Facade, Module

            class PriceSchema(BaseSchema):
                amount: int

            class PricesService(Service):
                @rest.query
                async def price(self) -> PriceSchema:
                    return PriceSchema(amount=12)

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
    api = Rest()
    api.include(consumer.module)

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        quote = await client.get("/api/example-b/v1/quote")
        hidden = await client.get("/api/example-a/v1/prices")
        paths = (await client.get("/api/example-b/v1/openapi.json")).json()[
            "paths"
        ]
    catalog_api = Rest()
    catalog_api.include(load_installed_module("example_a").module)
    async with TestRest(catalog_api.asgi(Boot(catalog_api))) as client:
        visible = await client.get("/api/example-a/v1/prices")

    # then
    assert quote.status_code == 200
    assert quote.json() == {"amount": 12}
    assert hidden.status_code == 404
    assert set(paths) == {"/quote"}
    assert visible.status_code == 200
    assert visible.json() == {"amount": 12}
