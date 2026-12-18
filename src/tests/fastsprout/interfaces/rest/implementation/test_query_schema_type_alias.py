"""Query schema aliases retain their validation and REST parameter marker."""

from typing import Annotated

from fastapi import Query

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest

from .test_query_schema_aliases import FilterSchema

type QueryFilters = Annotated[FilterSchema, Query()]
type SearchFilters = QueryFilters
type GenericFilters[T] = Annotated[T, Query()]
type BareFilters = FilterSchema


class GenericFiltersSchema[T](BaseSchema):
    limit_value: T


async def test_nested_type_alias_of_query_schema_uses_kebab_names() -> None:
    @rest.query
    async def find_items(filters: SearchFilters) -> FilterSchema:
        assert type(filters) is FilterSchema
        return filters

    @rest.query
    async def find_generic(
        filters: GenericFilters[FilterSchema],
    ) -> FilterSchema:
        assert type(filters) is FilterSchema
        return filters

    @rest.query
    async def find_default(filters: BareFilters = Query()) -> FilterSchema:  # noqa: B008
        assert type(filters) is FilterSchema
        return filters

    class Catalog(Facade):
        find = find_items
        generic = find_generic
        default = find_default

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/find?price-limit=3&category=books"
        )
        generic = await client.get(
            "/api/catalog/v0/generic?price-limit=4&category=books"
        )
        invalid = await client.get(
            "/api/catalog/v0/generic?price-limit=0&category=books"
        )
        default = await client.get(
            "/api/catalog/v0/default?price-limit=5&category=books"
        )
        parameters = (await client.get("/api/catalog/v0/openapi.json")).json()[
            "paths"
        ]["/find"]["get"]["parameters"]

    assert response.status_code == 200, response.text
    assert response.json()["priceLimit"] == 3
    assert generic.status_code == 200, generic.text
    assert generic.json()["priceLimit"] == 4
    assert default.status_code == 200, default.text
    assert default.json()["priceLimit"] == 5
    assert invalid.status_code == 422
    assert invalid.json()["detail"][0]["loc"] == ["query", "price-limit"]
    assert parameters[0]["name"] == "price-limit"


async def test_generic_query_schema_keeps_its_specialization() -> None:
    @rest.query
    async def find_items(
        filters: Annotated[GenericFiltersSchema[int], Query()],
    ) -> GenericFiltersSchema[int]:
        assert type(filters) is GenericFiltersSchema[int]
        return filters

    class Catalog(Facade):
        find = find_items

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/find?limit-value=3")
        invalid = await client.get("/api/catalog/v0/find?limit-value=invalid")

    assert response.status_code == 200, response.text
    assert response.json()["limitValue"] == 3
    assert invalid.status_code == 422
    assert invalid.json()["detail"][0]["loc"] == ["query", "limit-value"]
