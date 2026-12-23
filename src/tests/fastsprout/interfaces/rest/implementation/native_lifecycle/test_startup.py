from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from functools import partial
from unittest.mock import AsyncMock, call

import pytest
from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    Request,
)
from fastapi.testclient import TestClient

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


class HealthSchema(BaseSchema):
    ready: bool


@pytest.mark.asyncio
async def test_fastapi_startup_and_shutdown_run_while_modules_are_active() -> (
    None
):
    events: list[str] = []

    async def resource() -> AsyncIterator[bool]:
        events.append("module open")
        try:
            yield True
        finally:
            events.append("module close")

    @rest
    class HealthService:
        def __init__(self, value: bool = Depends(resource)) -> None:
            self.value = value

        @rest.query
        async def read(self) -> HealthSchema:
            return HealthSchema(ready=self.value)

    class Public(Facade):
        health: HealthService

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    async def shutdown() -> None:
        events.append("shutdown")

    app.router.on_startup.append(partial(events.append, "startup"))
    app.router.on_shutdown.append(shutdown)

    async with app.router.lifespan_context(app):
        assert events == ["module open", "startup"]

    assert events == ["module open", "startup", "shutdown", "module close"]


@pytest.mark.asyncio
async def test_fastapi_router_lifespan_is_composed_with_boot() -> None:
    events: list[str] = []

    @asynccontextmanager
    async def router_lifespan(app: FastAPI) -> AsyncIterator[None]:
        events.append("router open")
        try:
            yield
        finally:
            events.append("router close")

    api = Rest()
    app = api.asgi(Boot(api))
    router = APIRouter(lifespan=router_lifespan)
    router.on_startup.append(lambda: events.append("startup"))
    router.on_shutdown.append(lambda: events.append("shutdown"))
    app.include_router(router)

    async with app.router.lifespan_context(app):
        assert events == ["startup", "router open"]

    assert events == ["startup", "router open", "router close", "shutdown"]


@pytest.mark.asyncio
async def test_default_router_events_match_native_fastapi() -> None:
    native_events: list[str] = []
    rest_events: list[str] = []
    api = Rest()

    for app, events in (
        (FastAPI(), native_events),
        (api.asgi(Boot(api)), rest_events),
    ):
        router = APIRouter()
        router.on_startup.append(partial(events.append, "startup"))
        router.on_shutdown.append(partial(events.append, "shutdown"))
        app.include_router(router)
        async with app.router.lifespan_context(app):
            pass

    assert rest_events == native_events


@pytest.mark.asyncio
async def test_stateless_asgi_server_can_run_lifespan() -> None:
    # given
    api = Rest()
    app = api.asgi(Boot(api))
    receive = AsyncMock(
        side_effect=[
            {"type": "lifespan.startup"},
            {"type": "lifespan.shutdown"},
        ]
    )
    send = AsyncMock()

    # when
    await app({"type": "lifespan", "asgi": {"version": "3.0"}}, receive, send)

    # then
    assert send.await_args_list == [
        call({"type": "lifespan.startup.complete"}),
        call({"type": "lifespan.shutdown.complete"}),
    ]


def test_included_fastapi_lifespan_state_reaches_versioned_actions() -> None:
    @asynccontextmanager
    async def router_lifespan(app: FastAPI) -> AsyncIterator[dict[str, str]]:
        yield {"catalog_status": "ready"}

    @rest.query
    async def exposed_health(request: Request) -> str:
        return request.state.catalog_status

    class Public(Facade):
        health: Callable[..., Awaitable[str]] = exposed_health

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.include_router(APIRouter(lifespan=router_lifespan))

    with TestClient(app) as client:
        response = client.get("/api/public/v0/health")

    assert response.status_code == 200
    assert response.json() == "ready"


@pytest.mark.asyncio
async def test_failed_fastapi_startup_unwinds_modules_and_routes() -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[bool]:
        events.append("open")
        try:
            yield True
        finally:
            events.append("close")

    @rest
    class HealthService:
        def __init__(self, value: bool = Depends(resource)) -> None:
            self.value = value

        @rest.query
        async def read(self) -> HealthSchema:
            return HealthSchema(ready=self.value)

    class Public(Facade):
        health: HealthService

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    def fail() -> None:
        raise FastSproutError("startup failed")

    app.router.on_startup.append(fail)
    app.router.on_shutdown.append(lambda: events.append("shutdown"))

    with pytest.raises(FastSproutError, match="startup failed"):
        async with app.router.lifespan_context(app):
            pass

    assert events == ["open", "close"]
    assert not app.routes
