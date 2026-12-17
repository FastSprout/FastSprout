from typing import get_type_hints

import pytest
from fastapi.routing import APIRoute
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

from .fixtures import Item, ItemsFacade, ItemsService, NestedFacade


@pytest.mark.asyncio
async def test_nested_service_options_follow_nearest_declaration() -> None:
    api = Rest()
    api.include(Module(NestedFacade))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/nested/v0/openapi.json")).json()
    assert list(schema["paths"]) == ["/outer/inner/lookup"]
    operation = schema["paths"]["/outer/inner/lookup"]["get"]
    assert operation["tags"] == ["inner"]
    assert operation["summary"] == "Lookup"
    assert operation["description"] == "Inner description"
    assert operation["deprecated"] is True


@pytest.mark.asyncio
async def test_put_and_patch_options_remain_independent() -> None:
    api = Rest()
    api.include(Module(ItemsFacade))
    app = api.asgi(Boot(api))

    def operation_id(route: APIRoute) -> str:
        methods = route.methods or set()
        if {"PUT", "PATCH"} & methods:
            body = get_type_hints(route.endpoint)["item"]
            assert body.__name__ == "Item"
        return f"{route.endpoint.__module__}:{route.endpoint.__qualname__}"

    app.router.generate_unique_id_function = operation_id
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/items/v0/openapi.json")).json()
        put = await client.put("/api/items/v0/items/1", json={"value": 2})
        patch = await client.patch("/api/items/v0/items/1", json={"value": 3})
    operations = schema["paths"]["/items/{item_id}"]
    assert (operations["put"]["summary"], operations["put"]["tags"]) == (
        "Replace item",
        ["put"],
    )
    assert (operations["patch"]["summary"], operations["patch"]["tags"]) == (
        "Patch item",
        ["patch"],
    )
    assert (
        operations["put"]["operationId"]
        == f"{ItemsService.__module__}:ItemsService.replace"
    )
    assert operations["patch"]["operationId"] == (
        f"{ItemsService.__module__}:ItemsService.patch"
    )
    assert put.json() == {"value": 2}
    assert patch.json() == {"value": 3}


@pytest.mark.asyncio
async def test_patch_can_clear_inherited_status_without_affecting_put() -> None:
    @rest(status_code="HTTP_202_ACCEPTED")
    class RecordsService:
        @rest.query
        @rest.get("/records/{item_id}")
        async def read(self, item_id: int) -> Item:
            return Item(value=1)

        @rest.put("/records/{item_id}")
        async def replace(self, item_id: int, item: Item) -> Item:
            return item

        @rest.patch("/records/{item_id}", status_code=None)
        async def patch(self, item_id: int, item: Item) -> Item:
            return item

    class Public(Facade):
        records: RecordsService

        def __init__(self) -> None:
            self.records = RecordsService()

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        put = await client.put("/api/public/v0/records/1", json={"value": 2})
        patch = await client.patch(
            "/api/public/v0/records/1", json={"value": 3}
        )
    assert put.status_code == 202
    assert patch.status_code == 200
    assert patch.json() == {"value": 3}
