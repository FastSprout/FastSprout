from collections.abc import Awaitable, Callable
from http import HTTPStatus

import pytest
from fastapi import HTTPException, status
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

http_error = HTTPException


@pytest.mark.asyncio
async def test_openapi_documents_errors_not_caught_by_an_unrelated_handler() -> (
    None
):
    @rest.query
    async def exposed_item() -> str:
        try:
            error = HTTPException(404)
            raise error from None
        except ValueError:
            return "handled"

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        response = await client.get("/api/public/v0/item")

    assert response.status_code == 404
    assert "404" in schema["paths"]["/item"]["get"]["responses"]


@pytest.mark.asyncio
async def test_openapi_documents_static_http_exceptions_without_running_action() -> (
    None
):
    # given
    calls: list[int] = []

    @rest.query
    async def exposed_item(item_id: int) -> str:
        calls.append(item_id)
        if item_id == 1:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="not found"
            )
        if item_id == 2:
            raise HTTPException(HTTPStatus.CONFLICT)
        if item_id == 3:
            raise HTTPException(499)
        return "ok"

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        assert calls == []
        not_found = await client.get("/api/public/v0/item/1")
        conflict = await client.get("/api/public/v0/item/2")

    # then
    responses = schema["paths"]["/item/{item_id}"]["get"]["responses"]
    assert responses["404"]["description"] == "Not Found"
    assert responses["409"]["description"] == "Conflict"
    assert responses["499"]["description"] == "HTTP Error"
    assert [not_found.status_code, conflict.status_code] == [404, 409]


@pytest.mark.asyncio
async def test_openapi_ignores_nested_and_caught_raises_and_keeps_custom_descriptions() -> (
    None
):
    # given
    @rest.query
    async def exposed_item() -> str:
        def unused() -> None:
            raise HTTPException(418)

        try:
            raise HTTPException(401)
        except HTTPException:
            pass
        if unused:
            raise HTTPException(404)
        return "ok"

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.responses["404"] = {"description": "Custom missing response"}

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    responses = schema["paths"]["/item"]["get"]["responses"]
    assert responses["404"]["description"] == "Custom missing response"
    assert "401" not in responses
    assert "418" not in responses


class Item(BaseModel):
    value: int


@rest
class ItemsService:
    @rest.query
    async def read(self, item_id: int) -> Item:
        if item_id == 1:
            raise HTTPException(404)
        return Item(value=1)

    @rest.patch("/items/{item_id}")
    async def put(self, item_id: int, item: Item) -> Item:
        if item.value == 2:
            raise HTTPException(409)
        return item


class Public(Facade):
    items: ItemsService

    def __init__(self) -> None:
        self.items = ItemsService()


@pytest.mark.asyncio
async def test_patch_documents_its_own_errors() -> None:
    # given
    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        missing = await client.patch(
            "/api/public/v0/items/1", json={"value": 2}
        )
        conflict = await client.patch(
            "/api/public/v0/items/3", json={"value": 2}
        )

    # then
    responses = schema["paths"]["/items/{item_id}"]["patch"]["responses"]
    assert "404" not in responses
    assert "409" in responses
    assert [missing.status_code, conflict.status_code] == [409, 409]
