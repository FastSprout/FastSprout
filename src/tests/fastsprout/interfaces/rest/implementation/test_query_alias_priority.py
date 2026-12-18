"""Query names follow Pydantic's effective alias priority."""

from typing import Annotated

from fastapi import Query
from pydantic import Field, model_validator

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class FiltersSchema(BaseSchema):
    price_limit: int = Field(alias="unused-price", alias_priority=1)
    category_name: str = Field(
        validation_alias="unused-category", alias_priority=1
    )
    stock_level: int = Field(alias="stock", alias_priority=2)


async def test_query_schema_uses_effective_generated_aliases() -> None:
    @rest.query
    async def find_items(
        filters: Annotated[FiltersSchema, Query()],
    ) -> FiltersSchema:
        return filters

    class Catalog(Facade):
        find = find_items

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/find?price-limit=3&category-name=books&stock=2"
        )
        spec = (await client.get("/api/catalog/v0/openapi.json")).json()

    assert response.status_code == 200, response.text
    assert response.json() == {
        "priceLimit": 3,
        "categoryName": "books",
        "stock": 2,
    }
    parameters = spec["paths"]["/find"]["get"]["parameters"]
    assert [parameter["name"] for parameter in parameters] == [
        "price-limit",
        "category-name",
        "stock",
    ]


async def test_query_schema_validator_receives_native_aliases() -> None:
    seen: list[object] = []

    class ValidatedSchema(BaseSchema):
        price_limit: int

        @model_validator(mode="before")
        @classmethod
        def remember(cls, value: object) -> object:
            seen.append(value)
            return value

    @rest.query
    async def find_items(
        filters: Annotated[ValidatedSchema, Query()],
    ) -> ValidatedSchema:
        return filters

    class Catalog(Facade):
        find = find_items

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        kebab = await client.get("/api/catalog/v0/find?price-limit=3")
        camel = await client.get("/api/catalog/v0/find?priceLimit=4")
        spec = (await client.get("/api/catalog/v0/openapi.json")).json()

    assert kebab.status_code == camel.status_code == 200
    assert seen == [{"priceLimit": "3"}, {"priceLimit": "4"}]
    assert spec["paths"]["/find"]["get"]["parameters"][0]["name"] == (
        "price-limit"
    )
