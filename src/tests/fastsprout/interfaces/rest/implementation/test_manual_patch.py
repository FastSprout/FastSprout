"""Explicit PATCH routes keep native FastAPI behavior."""

from collections.abc import Awaitable, Callable

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, RootModel

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class Item(BaseModel):
    value: int


class Labels(RootModel[list[str]]):
    pass


@pytest.mark.asyncio
async def test_standalone_patch_does_not_invoke_reader_or_writer() -> None:
    # given
    @rest.get("/items/{item_id}")
    async def exposed_read(item_id: int) -> Item:
        raise AssertionError("Standalone PATCH must not read")

    @rest.put("/items/{item_id}")
    async def exposed_replace(item_id: int, item: Item) -> Item:
        raise AssertionError("Standalone PATCH must not call PUT")

    @rest.patch("/items/{item_id}")
    async def exposed_patch(item_id: int, value: int) -> int:
        return item_id + value

    class Public(Facade):
        read: Callable[..., Awaitable[Item]] = exposed_read

        replace: Callable[..., Awaitable[Item]] = exposed_replace

        patch: Callable[..., Awaitable[int]] = exposed_patch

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
        response = await client.patch(
            "/api/public/v0/items/1", params={"value": 2}
        )

    # then
    assert response.status_code == 200
    assert response.json() == 3


@pytest.mark.asyncio
async def test_standalone_patch_preserves_native_root_payload() -> None:
    @rest.patch("/labels")
    async def exposed_patch(labels: Labels) -> Labels:
        return labels

    class Public(Facade):
        patch: Callable[..., Awaitable[Labels]] = exposed_patch

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.patch("/api/public/v0/labels", json=["new"])
        invalid = await client.patch(
            "/api/public/v0/labels", json={"root": ["new"]}
        )

    assert response.status_code == 200
    assert response.json() == ["new"]
    assert invalid.status_code == 422


@pytest.mark.asyncio
async def test_get_and_put_do_not_create_patch() -> None:
    # given
    @rest.get("/items/{item_id}")
    async def read(item_id: int) -> Item:
        return Item(value=item_id)

    @rest.put("/items/{item_id}")
    async def replace(item_id: int, item: Item) -> Item:
        return item

    class Public(Facade):
        current: Callable[..., Awaitable[Item]] = read

        item: Callable[..., Awaitable[Item]] = replace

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
        get = await client.get("/api/public/v0/items/1")
        put = await client.put("/api/public/v0/items/1", json={"value": 2})
        patch = await client.patch("/api/public/v0/items/1", json={"value": 2})

    # then
    assert get.json() == {"value": 1}
    assert put.status_code == 200
    assert patch.status_code == 405


@pytest.mark.asyncio
async def test_put_and_patch_on_one_action_are_rejected() -> None:
    # given
    async def replace(item_id: int, item: Item) -> Item:
        return item

    combined = rest.patch()(rest.put("/items/{item_id}")(replace))

    class Public(Facade):
        item: Callable[..., Awaitable[Item]] = combined

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    with pytest.raises(FastSproutError) as caught:
        async with app.router.lifespan_context(app):
            pytest.fail("Incompatible methods were registered")

    # then
    assert "Incompatible REST decorators" in str(caught.value)
