"""Query schema names must not change the schema's other interfaces."""

from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import Query, Request
from pydantic import (
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest

calls: list[tuple[str, type[object]]] = []


class FilterSchema(BaseSchema):
    model_config = ConfigDict(extra="forbid")

    price_limit: int = Field(gt=0)
    category_name: str = Field(alias="category")
    product_tags: list[str] = Field(default_factory=list)
    display_label: str = Field(default="default", serialization_alias="label")

    @field_validator("price_limit")
    @classmethod
    def remember_validation(cls, value: int) -> int:
        calls.append(("field", cls))
        return value

    @model_validator(mode="after")
    def remember_model(self) -> "FilterSchema":
        calls.append(("model", type(self)))
        return self


class ResultSchema(BaseSchema):
    price: int
    tags: list[str]
    original_type: bool
    raw_query: str


async def test_query_schema_uses_kebab_names_without_changing_json() -> None:
    @rest.query
    async def find_items(
        filters: Annotated[FilterSchema, Query()], request: Request
    ) -> ResultSchema:
        return ResultSchema(
            price=filters.price_limit,
            tags=filters.product_tags,
            original_type=type(filters) is FilterSchema,
            raw_query=request.url.query,
        )

    @rest.post("/body")
    async def post_body(filters: FilterSchema) -> FilterSchema:
        return filters

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = find_items
        body: Callable[..., Awaitable[FilterSchema]] = post_body

    api = Rest()
    api.include(Module(Catalog))
    calls.clear()
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/find?price-limit=3&category=books&product-tags=a&product-tags=b"
        )
        invalid = await client.get(
            "/api/catalog/v0/find?price-limit=0&category=books"
        )
        assert calls == [("field", FilterSchema), ("model", FilterSchema)]
        camel = await client.get(
            "/api/catalog/v0/find?priceLimit=3&category=books"
        )
        duplicate = await client.get(
            "/api/catalog/v0/find?price-limit=3&priceLimit=7&category=books"
        )
        spec = (await client.get("/api/catalog/v0/openapi.json")).json()
        body_response = await client.post(
            "/api/catalog/v0/body", json={"priceLimit": 4, "category": "books"}
        )
        invalid_body = await client.post(
            "/api/catalog/v0/body", json={"price-limit": 4, "category": "books"}
        )

    assert response.status_code == 200, response.text
    assert response.json() == {
        "price": 3,
        "tags": ["a", "b"],
        "originalType": True,
        "rawQuery": "price-limit=3&category=books&product-tags=a&product-tags=b",
    }
    assert invalid.status_code == 422
    assert camel.status_code == 200
    assert camel.json()["price"] == 3
    assert invalid.json()["detail"][0]["loc"] == ["query", "price-limit"]
    assert duplicate.status_code == 422
    assert duplicate.json()["detail"][0]["loc"] == ["query", "priceLimit"]
    assert duplicate.json()["detail"][0]["input"] == "7"
    params = spec["paths"]["/find"]["get"]["parameters"]
    assert [item["name"] for item in params] == [
        "price-limit",
        "category",
        "product-tags",
        "display-label",
    ]
    assert body_response.status_code == 200
    assert body_response.json()["label"] == "default"
    assert invalid_body.status_code == 422


async def test_query_schema_openapi_with_another_query_parameter() -> None:
    @rest.query
    async def find_items(
        filters: Annotated[FilterSchema, Query()], page: int
    ) -> ResultSchema:
        return ResultSchema(
            price=filters.price_limit,
            tags=filters.product_tags,
            original_type=True,
            raw_query=str(page),
        )

    @rest.post("/body")
    async def post_body(filters: FilterSchema) -> FilterSchema:
        return filters

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = find_items
        body: Callable[..., Awaitable[FilterSchema]] = post_body

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/openapi.json")

    assert response.status_code == 200
    openapi = response.json()
    params = openapi["paths"]["/find"]["get"]["parameters"]
    names = [item["name"] for item in params]
    fields = ["price-limit", "category", "product-tags", "display-label"]
    if names == ["filters", "page"]:
        properties = params[0]["schema"]["properties"]
        assert list(properties) == fields
        assert params[0]["schema"]["required"] == ["price-limit", "category"]
        assert properties["price-limit"]["exclusiveMinimum"] == 0
    else:
        assert names == [*fields, "page"]
        assert params[0]["schema"]["exclusiveMinimum"] == 0
    body = openapi["paths"]["/body"]["post"]["requestBody"]["content"]
    body_ref = body["application/json"]["schema"]["$ref"].split("/")[-1]
    body_fields = openapi["components"]["schemas"][body_ref]["properties"]
    keys = set(body_fields)
    assert keys == {"priceLimit", "category", "productTags", "displayLabel"}


async def test_kebab_query_field_collision_is_rejected() -> None:
    class CollisionSchema(BaseSchema):
        price_limit: int
        special: int = Field(alias="price-limit")

    @rest.query
    async def find_items(
        filters: Annotated[CollisionSchema, Query()],
    ) -> ResultSchema:
        return ResultSchema(
            price=filters.price_limit,
            tags=[],
            original_type=True,
            raw_query="",
        )

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = find_items

    api = Rest()
    api.include(Module(Catalog))
    with pytest.raises(FastSproutError, match="price-limit"):
        async with TestRest(api.asgi(Boot(api))):
            pass


class RecursiveQuerySchema(BaseSchema):
    search_term: str
    parent: "RecursiveQuerySchema | None" = None


async def test_recursive_query_schema_retains_original_type() -> None:
    @rest.query
    async def find_items(
        filters: Annotated[RecursiveQuerySchema, Query()],
    ) -> ResultSchema:
        return ResultSchema(
            price=len(filters.search_term),
            tags=[],
            original_type=type(filters) is RecursiveQuerySchema,
            raw_query="",
        )

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = find_items

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/find?search-term=book")
        spec = await client.get("/api/catalog/v0/openapi.json")

    assert response.status_code == 200, response.text
    assert response.json()["originalType"] is True
    assert response.json()["price"] == 4
    assert spec.status_code == 200
    assert (
        spec.json()["paths"]["/find"]["get"]["parameters"][0]["name"]
        == "search-term"
    )


async def test_recursive_query_openapi_with_other_parameter() -> None:
    @rest.query
    async def find_items(
        filters: Annotated[RecursiveQuerySchema, Query()], page: int
    ) -> ResultSchema:
        return ResultSchema(
            price=len(filters.search_term),
            tags=[],
            original_type=True,
            raw_query=str(page),
        )

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = find_items

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/openapi.json")

    assert response.status_code == 200
    openapi = response.json()
    params = openapi["paths"]["/find"]["get"]["parameters"]
    names = [item["name"] for item in params]
    if names == ["filters", "page"]:
        query = params[0]["schema"]
        assert set(query["properties"]) == {"search-term", "parent"}
        assert query["required"] == ["search-term"]
        parent_schema = query["properties"]["parent"]
    else:
        assert names == ["search-term", "parent", "page"]
        parent_schema = params[1]["schema"]
    parent = parent_schema["anyOf"][0]["$ref"].split("/")[-1]
    nested = openapi["components"]["schemas"][parent]
    assert set(nested["properties"]) == {"searchTerm", "parent"}


class CustomAliasSchema(BaseSchema):
    model_config = ConfigDict(alias_generator=lambda name: f"custom-{name}")

    price_limit: int


async def test_custom_query_alias_generator_is_preserved() -> None:
    @rest.query
    async def find_items(
        filters: Annotated[CustomAliasSchema, Query()],
    ) -> ResultSchema:
        return ResultSchema(
            price=filters.price_limit,
            tags=[],
            original_type=type(filters) is CustomAliasSchema,
            raw_query="",
        )

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = find_items

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/find?custom-price_limit=3")
        spec = await client.get("/api/catalog/v0/openapi.json")

    assert response.status_code == 200
    assert response.json()["originalType"] is True
    assert (
        spec.json()["paths"]["/find"]["get"]["parameters"][0]["name"]
        == "custom-price_limit"
    )
