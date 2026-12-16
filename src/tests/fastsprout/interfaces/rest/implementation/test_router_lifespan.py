from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import pytest
from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from starlette.routing import Mount
from starlette.types import Receive, Scope, Send

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


def mounted_version(app: FastAPI) -> FastAPI:
    mount = next(route for route in app.routes if isinstance(route, Mount))
    assert isinstance(mount.app, FastAPI)
    return mount.app


@pytest.mark.parametrize("include_on_router", [False, True])
def test_root_router_lifespan_wraps_version_lifespan(
    include_on_router: bool,
) -> None:
    # given
    events: list[str] = []

    @asynccontextmanager
    async def root_router(_: FastAPI) -> AsyncIterator[dict[str, str]]:
        events.append("root open")
        try:
            yield {"root_value": "ready"}
        finally:
            events.append("root close")

    @asynccontextmanager
    async def version_router(_: FastAPI) -> AsyncIterator[None]:
        events.append("version open")
        try:
            yield
        finally:
            events.append("version close")

    @asynccontextmanager
    async def configure(app: FastAPI) -> AsyncIterator[None]:
        version = mounted_version(app)
        version.include_router(APIRouter(lifespan=version_router))
        yield

    @rest.get("/health")
    async def exposed_health() -> bool:
        return True

    class Public(Facade):
        health: Callable[..., Awaitable[bool]] = exposed_health

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api), factory=lambda app: app(lifespan=configure))
    owner = app.router if include_on_router else app
    owner.include_router(APIRouter(lifespan=root_router))

    # when
    with TestClient(app) as client:
        response = client.get("/api/public/v0/health")
        state = client.app_state.copy()

    # then
    assert response.json() is True
    assert state["root_value"] == "ready"
    assert events == [
        "root open",
        "version open",
        "version close",
        "root close",
    ]


def test_version_lifespan_state_does_not_replace_root_middleware_state() -> (
    None
):
    # given
    @asynccontextmanager
    async def version_lifespan(_: FastAPI) -> AsyncIterator[dict[str, str]]:
        yield {"label": "version", "local": "private"}

    @asynccontextmanager
    async def configure(app: FastAPI) -> AsyncIterator[dict[str, str]]:
        version = mounted_version(app)
        version.include_router(APIRouter(lifespan=version_lifespan))
        yield {"label": "root", "local": "root local"}

    @rest.get("/state")
    async def exposed_sample(request: Request) -> list[str]:
        request.state.observed = request.state.label
        request.state.label = "changed"
        del request.state.local
        state = request.scope["state"]
        return [
            request.state.sent,
            request.state.observed,
            state.copy()["label"],
            ",".join(sorted(state)),
        ]

    class Public(Facade):
        sample: Callable[..., Awaitable[list[str]]] = exposed_sample

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api), factory=lambda app: app(lifespan=configure))

    @app.middleware("http")
    async def root_state(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request.state.sent = request.state.label
        response = await call_next(request)
        response.headers["x-root"] = request.state.label
        response.headers["x-local"] = getattr(request.state, "local", "missing")
        response.headers["x-observed"] = request.state.observed
        return response

    # when
    with TestClient(app) as client:
        response = client.get("/api/public/v0/state")

    # then
    assert response.json() == [
        "root",
        "version",
        "changed",
        "label,observed,sent",
    ]
    assert response.headers["x-root"] == "root"
    assert response.headers["x-local"] == "root local"
    assert response.headers["x-observed"] == "version"


@pytest.mark.parametrize(
    ("use_local_default", "expected"), [(False, "root"), (True, "version")]
)
def test_router_default_uses_its_own_lifespan_state(
    use_local_default: bool,
    expected: str,
) -> None:
    # given
    async def fallback(scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope)
        await JSONResponse(request.state.label, status_code=404)(
            scope, receive, send
        )

    @asynccontextmanager
    async def version_lifespan(_: FastAPI) -> AsyncIterator[dict[str, str]]:
        yield {"label": "version"}

    @asynccontextmanager
    async def configure(app: FastAPI) -> AsyncIterator[dict[str, str]]:
        version = mounted_version(app)
        version.include_router(APIRouter(lifespan=version_lifespan))
        version.router.default = (
            fallback if use_local_default else version.router.default
        )
        yield {"label": "root"}

    @rest.query
    async def exposed_detail() -> bool:
        return True

    class Public(Facade):
        detail: Callable[..., Awaitable[bool]] = exposed_detail

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api), factory=lambda app: app(lifespan=configure))
    app.router.default = fallback

    # when
    with TestClient(app) as client:
        native = client.get("/missing")
        version = client.get("/api/public/v0/missing")

    # then
    assert native.json() == "root"
    assert version.json() == expected
