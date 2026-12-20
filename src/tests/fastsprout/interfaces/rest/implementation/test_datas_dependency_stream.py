"""Keep DataS and service dependency resources alive during streaming."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import nullcontext
from functools import partial

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.requests import ClientDisconnect
from starlette.types import Receive, Scope, Send

from fastsprout.actions import DataS
from fastsprout.boot import Boot
from fastsprout.core import Depends, FastSproutError
from fastsprout.data import DataR
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.data import TestSQLite
from fastsprout.testing.interfaces import TestRest

from .stream_actions.test_lifecycle import send_then_disconnect
from .test_crud import ItemEntity, configure


async def audit_dependency(events: list[str]) -> AsyncIterator[None]:
    owner = asyncio.current_task()
    value = len(events)
    events.append(f"open:{value}")
    try:
        yield
    except FastSproutError:
        events.append(f"error:{value}")
        raise
    finally:
        assert asyncio.current_task() is owner
        events.append(f"close:{value}")


@pytest.mark.parametrize("fails", [False, True])
async def test_datas_stream_closes_service_dependency(fails: bool) -> None:
    events: list[str] = []

    @rest
    class ItemsService(DataS[ItemEntity]):
        audit = Depends(partial(audit_dependency, events))

        @rest.query
        async def books(self) -> AsyncGenerator[ItemEntity, None]:
            async for item in self.stream(ItemEntity.name.eq("Book")):
                events.append("item")
                yield item
                if fails:
                    raise FastSproutError("stream failed")

    class Catalog(Facade):
        items: ItemsService

    module = Module(Catalog, configure=configure)
    api = Rest()
    api.include(module)
    async with TestSQLite(ItemEntity):
        async with DataR() as datar:
            await DataS(ItemEntity).create(ItemEntity(name="Book"), datar=datar)
        async with module as catalog:
            expectation = (
                pytest.raises(FastSproutError, match="stream failed")
                if fails
                else nullcontext()
            )
            with expectation:
                values = [item.name async for item in catalog.items.books()]
        direct_events = events.copy()

        events.clear()
        async with TestRest(api.asgi(Boot(api))) as client:
            expectation = (
                pytest.raises(FastSproutError, match="stream failed")
                if fails
                else nullcontext()
            )
            with expectation:
                response = await client.get("/api/catalog/v0/items/books")
        http_events = events.copy()

        events.clear()
        async with module as catalog:
            stream = catalog.items.books()
            assert (await anext(stream)).name == "Book"
            await stream.aclose()
            assert events == ["open:0", "open:1", "item", "close:1", "close:0"]

    if not fails:
        assert values == ["Book"]
        assert response.status_code == 200
        assert b'"name":"Book"' in response.content
    assert (
        http_events
        == direct_events
        == [
            "open:0",
            "open:1",
            "item",
            *(["error:1"] if fails else []),
            "close:1",
            *(["error:0"] if fails else []),
            "close:0",
        ]
    )


async def test_datas_stream_closes_on_http_disconnect() -> None:
    events: list[str] = []

    @rest
    class ItemsService(DataS[ItemEntity]):
        audit = Depends(partial(audit_dependency, events))

        @rest.query
        async def books(self) -> AsyncGenerator[ItemEntity, None]:
            async for item in self.stream(ItemEntity.name.eq("Book")):
                events.append("item")
                yield item

    class Catalog(Facade):
        items: ItemsService

    api = Rest()
    api.include(Module(Catalog, configure=configure))
    app = api.asgi(Boot(api))
    chunks: list[bytes] = []

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": "2.4"}
        await app(scope, receive, partial(send_then_disconnect, chunks, send))

    async with TestSQLite(ItemEntity):
        async with DataR() as datar:
            await DataS(ItemEntity).create(ItemEntity(name="Book"), datar=datar)
        async with (
            app.router.lifespan_context(app),
            AsyncClient(
                transport=ASGITransport(app=transport), base_url="http://test"
            ) as client,
        ):
            with pytest.raises(ClientDisconnect):
                await client.get("/api/catalog/v0/items/books")

    assert len(chunks) == 1
    assert events == ["open:0", "open:1", "item", "close:1", "close:0"]
