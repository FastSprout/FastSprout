"""Query alias mapping preserves custom validation error details."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Query
from pydantic import Field, field_validator
from pydantic_core import PydanticCustomError

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class FilterSchema(BaseSchema):
    price_limit: int

    @field_validator("price_limit")
    @classmethod
    def reject(cls, value: int) -> int:
        raise PydanticCustomError(
            "custom_limit",
            "bad {first}",
            {"other": "CHANGE", "first": "{other}"},
        )


class ResultSchema(BaseSchema):
    price: int


async def test_custom_error_keeps_message_and_context() -> None:
    @rest.query
    async def find_items(
        filters: Annotated[FilterSchema, Query()],
    ) -> ResultSchema:
        return ResultSchema(price=filters.price_limit)

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = find_items

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/find?price-limit=3")

    assert response.status_code == 422
    detail = response.json()["detail"][0]
    assert detail["type"] == "custom_limit"
    assert detail["msg"] == "bad {other}"
    assert detail["ctx"] == {"other": "CHANGE", "first": "{other}"}
    assert detail["loc"] == ["query", "price-limit"]


class ExplicitFilterSchema(BaseSchema):
    price_limit: int = Field(alias="limit")


async def test_explicit_query_alias_is_preserved() -> None:
    @rest.query
    async def find_items(
        filters: Annotated[ExplicitFilterSchema, Query()],
    ) -> ResultSchema:
        return ResultSchema(price=filters.price_limit)

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = find_items

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/find?limit=3")
        spec = await client.get("/api/catalog/v0/openapi.json")

    assert response.status_code == 200
    assert response.json()["price"] == 3
    assert (
        spec.json()["paths"]["/find"]["get"]["parameters"][0]["name"] == "limit"
    )


error_renderings: list[str] = []


class CountingError(ValueError):
    def __str__(self) -> str:
        error_renderings.append("rendered")
        return "rejected"


class CountingFilterSchema(BaseSchema):
    price_limit: int

    @field_validator("price_limit")
    @classmethod
    def reject(cls, value: int) -> int:
        raise CountingError


async def test_custom_error_rendering_matches_native_fastapi() -> None:
    async def find_items(
        filters: Annotated[CountingFilterSchema, Query()],
    ) -> ResultSchema:
        return ResultSchema(price=filters.price_limit)

    exposed = rest.query(find_items)

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = exposed

    api = Rest()
    api.include(Module(Catalog))
    app = api.asgi(Boot(api))
    app.get("/native")(find_items)
    async with TestRest(app) as client:
        error_renderings.clear()
        native = await client.get("/native?priceLimit=3")
        expected = len(error_renderings)
        error_renderings.clear()
        response = await client.get("/api/catalog/v0/find?price-limit=3")

    assert native.status_code == response.status_code == 422
    assert len(error_renderings) == expected


async def test_custom_error_rendering_with_dependency_overrides() -> None:
    async def filters(
        value: Annotated[CountingFilterSchema, Query()],
    ) -> CountingFilterSchema:
        return value

    async def unused() -> None:
        return None

    async def find_items(
        value: Annotated[CountingFilterSchema, Depends(filters)],
    ) -> ResultSchema:
        return ResultSchema(price=value.price_limit)

    class Catalog(Facade):
        find: Callable[..., Awaitable[ResultSchema]] = rest.query(find_items)

    api = Rest()
    api.include(Module(Catalog))
    app = api.asgi(Boot(api))
    app.get("/native")(find_items)
    app.dependency_overrides[unused] = unused
    async with TestRest(app) as client:
        error_renderings.clear()
        native = await client.get("/native?priceLimit=3")
        expected = len(error_renderings)
        error_renderings.clear()
        response = await client.get("/api/catalog/v0/find?price-limit=3")

    assert native.status_code == response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", "price-limit"]
    assert len(error_renderings) == expected
