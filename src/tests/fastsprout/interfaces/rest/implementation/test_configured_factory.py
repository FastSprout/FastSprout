"""A configured application factory is used on both REST startup paths."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


async def native() -> str:
    return "native"


class ItemSchema(BaseSchema):
    value: str


@rest.query
async def exposed() -> ItemSchema:
    return ItemSchema(value="module")


class Public(Facade):
    item: Callable[..., Awaitable[ItemSchema]] = exposed


@pytest.mark.asyncio
@pytest.mark.parametrize("external", [False, True])
async def test_factory_keeps_native_routes_and_lifespan(external: bool) -> None:
    # given
    events: list[str] = []

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        events.append("start")
        yield
        events.append("stop")

    def configure(app: FastAPI) -> None:
        app.router.lifespan_context = lifespan
        app.add_api_route("/native", native)

    async def serve(app: FastAPI) -> None:
        async with (
            app.router.lifespan_context(app),
            AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            assert (await client.get("/native")).json() == "native"
            assert (await client.get("/api/public/v0/item")).json() == {
                "value": "module"
            }

    api = Rest(configure=configure, serve=serve)
    api.include(Module(Public))
    runtime = Boot(api)

    # when
    if external:
        await serve(api.asgi(runtime))
    else:
        await runtime.run()

    # then
    assert events == ["start", "stop"]


@pytest.mark.asyncio
async def test_asgi_factory_runs_configure_callback() -> None:
    # given
    def configure(app: FastAPI) -> None:
        app.title += " configured"

    api = Rest(configure=configure)

    # when
    app = api.asgi(
        Boot(api), factory=lambda app_type: app_type(title="override")
    )

    # then
    assert app.title == "override configured"
