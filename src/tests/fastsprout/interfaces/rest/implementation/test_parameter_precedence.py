from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import Path, Query
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, Field

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
async def test_last_fastapi_marker_controls_generated_path_and_alias() -> None:
    @rest.query
    async def exposed_item(
        item_id: Annotated[int, Query(), Path(alias="id")],
    ) -> int:
        return item_id

    @rest.query
    async def exposed_product(
        product_id: Annotated[int, Path(alias="old"), Path(alias="id")],
    ) -> int:
        return product_id

    count_limit = Query(2, gt=0)

    @rest.get("/search")
    async def exposed_search(
        min_count: Annotated[int, Field(gt=0)],
        search_term: Annotated[str, Path(), Query(alias="search_term")],
        max_count: int = count_limit,
    ) -> str:
        return f"{search_term}:{min_count}:{max_count}"

    class Public(Facade):
        item: Callable[..., Awaitable[int]] = exposed_item

        product: Callable[..., Awaitable[int]] = exposed_product

        search: Callable[..., Awaitable[str]] = exposed_search

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        item = await client.get("/api/public/v0/item/42")
        product = await client.get("/api/public/v0/product/43")
        search = await client.get(
            "/api/public/v0/search",
            params={"min-count": 1, "search_term": "hello", "max-count": 3},
        )
        invalid = await client.get(
            "/api/public/v0/search",
            params={"min-count": 1, "search_term": "hello", "max-count": 0},
        )
        invalid_implicit = await client.get(
            "/api/public/v0/search",
            params={"search_term": "hello", "min-count": 0},
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    assert item.json() == 42
    assert product.json() == 43
    assert search.json() == "hello:1:3"
    assert invalid.status_code == invalid_implicit.status_code == 422
    assert "/item/{id}" in schema["paths"]
    assert "/product/{id}" in schema["paths"]
    parameters = schema["paths"]["/search"]["get"]["parameters"]
    assert [(param["name"], param["in"]) for param in parameters] == [
        ("min-count", "query"),
        ("search_term", "query"),
        ("max-count", "query"),
    ]


class Item(BaseModel):
    value: int


@pytest.mark.asyncio
async def test_patch_uses_last_path_alias() -> None:
    @rest
    class ItemsService:
        @rest.query
        async def read(
            self, item_id: Annotated[int, Path(alias="old"), Path(alias="id")]
        ) -> Item:
            return Item(value=1)

        @rest.patch("/items/{id}")
        async def update(
            self,
            item_id: Annotated[int, Path(alias="old"), Path(alias="id")],
            item: Item,
        ) -> Item:
            return item

    class Public(Facade):
        items: ItemsService

        def __init__(self) -> None:
            self.items = ItemsService()

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.patch(
            "/api/public/v0/items/1", json={"value": 2}
        )
    assert response.status_code == 200
    assert response.json() == {"value": 2}
