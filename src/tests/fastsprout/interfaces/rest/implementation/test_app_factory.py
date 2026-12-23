"""Verify native constructor configuration on the generated ASGI app."""

from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, nullcontext
from unittest.mock import Mock

import pytest
from fastapi import APIRouter, FastAPI, Request, WebSocket
from fastapi.testclient import TestClient
from starlette.routing import Mount

from fastsprout.boot import Boot
from fastsprout.core.exceptions import FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@rest.query
async def exposed_health(request: Request) -> str:
    return request.state.health


@rest.query
async def exposed_telemetry(request: Request) -> bool:
    return "fastapi.telemetry" in request.scope


class Public(Facade):
    health: Callable[..., Awaitable[str]] = exposed_health

    telemetry: Callable[..., Awaitable[bool]] = exposed_telemetry


def test_fastapi_constructor_and_lifespan() -> None:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[dict[str, str]]:
        assert app.title == "Inventory"
        yield {"health": "ready"}

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(
        Boot(api),
        factory=lambda application: application(
            title="Inventory",
            lifespan=lifespan,
            openapi_url="/schema.json",
            docs_url=None,
        ),
    )
    native_openapi = app.openapi

    def custom_openapi() -> dict[str, object]:
        return {**native_openapi(), "x-inventory": True}

    app.openapi = custom_openapi  # pyright: ignore[reportAttributeAccessIssue]

    with TestClient(app) as client:
        assert client.get("/api/public/v0/health").json() == "ready"
        assert client.get("/api/public/v0/docs").status_code == 404
        versioned = client.get("/api/public/v0/schema.json").json()
        native = client.get("/schema.json").json()

    assert versioned["info"] == {"title": "Inventory", "version": "0"}
    assert versioned["x-inventory"] is True
    assert "/health" in versioned["paths"]
    assert native["paths"] == {}


@pytest.mark.parametrize("fails", [False, True])
def test_version_runs_the_lifespan_of_its_included_router(fails: bool) -> None:
    # given
    events: list[str] = []

    @asynccontextmanager
    async def router_lifespan(app: FastAPI) -> AsyncIterator[dict[str, str]]:
        events.append(f"{app.version} start")
        try:
            if fails:
                raise FastSproutError("Version startup failed")
            yield {"health": "version ready"}
        finally:
            events.append(f"{app.version} stop")

    @asynccontextmanager
    async def root_lifespan(app: FastAPI) -> AsyncIterator[dict[str, str]]:
        events.append("root start")
        version = next(
            route.app
            for route in app.routes
            if isinstance(route, Mount) and route.path == "/api/public/v0"
        )
        assert isinstance(version, FastAPI)
        version.include_router(APIRouter(lifespan=router_lifespan))
        try:
            yield {"health": "root ready"}
        finally:
            events.append("root stop")

    async def health(request: Request) -> str:
        return request.state.health

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api), factory=lambda app: app(lifespan=root_lifespan))
    app.get("/health")(health)

    expected_error = (
        pytest.raises(FastSproutError, match="Version startup failed")
        if fails
        else nullcontext()
    )
    # when
    with expected_error, TestClient(app) as client:
        version = client.get("/api/public/v0/health")
        root = client.get("/health")

        # then
        assert version.json() == "version ready"
        assert root.json() == "root ready"

    # then
    assert events == ["root start", "0 start", "0 stop", "root stop"]
    assert not any(isinstance(route, Mount) for route in app.routes)


def test_version_preserves_openapi_extension_added_during_lifespan() -> None:
    # given
    @asynccontextmanager
    async def extend_openapi(app: FastAPI) -> AsyncIterator[None]:
        app.openapi()["x-from-startup"] = True
        yield

    @asynccontextmanager
    async def configure(app: FastAPI) -> AsyncIterator[None]:
        version = next(
            route.app for route in app.routes if isinstance(route, Mount)
        )
        assert isinstance(version, FastAPI)
        version.include_router(APIRouter(lifespan=extend_openapi))
        yield

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api), factory=lambda app: app(lifespan=configure))

    # when
    with TestClient(app) as client:
        schema = client.get("/api/public/v0/openapi.json").json()

    # then
    assert schema["x-from-startup"] is True


@pytest.mark.parametrize(
    ("enabled", "other_signals"), [(True, False), (False, False), (False, True)]
)
def test_fastapi_constructor_preserves_native_telemetry(
    monkeypatch: pytest.MonkeyPatch, enabled: bool, other_signals: bool
) -> None:
    _ = pytest.importorskip("fastapi.telemetry")
    trace = pytest.importorskip("opentelemetry.trace")
    api = Rest()
    api.include(Module(Public))
    tracer_provider = Mock()
    tracer_provider.get_tracer.return_value = trace.NoOpTracer()
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: tracer_provider)

    def factory(application: type[FastAPI]) -> FastAPI:
        return application(
            telemetry={
                "tracing": enabled,
                "metrics": other_signals,
                "logs": other_signals,
                "auto_configure": False,
                "exclude": lambda _: True,
            }
        )

    app = api.asgi(Boot(api), factory=factory)
    native = factory(FastAPI)

    @native.get("/telemetry")
    async def telemetry(request: Request) -> bool:
        return "fastapi.telemetry" in request.scope

    with TestClient(app) as client, TestClient(native) as reference:
        generated = client.get("/api/public/v0/telemetry").json()
        expected = reference.get("/telemetry").json()

    assert generated is expected
    if not other_signals:
        assert generated is enabled
    tracer_provider.get_tracer.assert_not_called()


@pytest.mark.parametrize("prefix_key", [False, True])
def test_native_router_prefix_applies_inside_version(prefix_key: bool) -> None:
    async def lookup(shop_id: int) -> int:
        return shop_id

    async def push(websocket: WebSocket, shop_id: int) -> None:
        await websocket.accept()
        await websocket.send_json(shop_id)

    prefix = "/catalog/{shop_id}" if prefix_key else "/catalog"
    route = "/current" if prefix_key else "/current/{shop_id}"
    websocket_route = route.replace("current", "events")
    path = prefix + route
    actual_path = path.format(shop_id=7)
    socket_path = (prefix + websocket_route).format(shop_id=7)

    class Catalog(Facade):
        current = rest.query(lookup)
        events = rest.websocket(websocket_route)(push)

    api = Rest(prefix="/gateway")
    api.include(Module(Catalog))
    app = api.asgi(Boot(api))
    native = FastAPI()
    app.router.prefix = native.router.prefix = prefix
    native.get(route)(lookup)
    native.websocket(websocket_route)(push)

    with TestClient(app) as client, TestClient(native) as reference:
        actual = client.get("/gateway/catalog/v0" + actual_path)
        expected = reference.get(actual_path)
        schema = client.get("/gateway/catalog/v0/openapi.json").json()
        native_schema = reference.get("/openapi.json").json()
        with (
            client.websocket_connect(
                "/gateway/catalog/v0" + socket_path
            ) as socket,
            reference.websocket_connect(socket_path) as native_socket,
        ):
            assert socket.receive_json() == native_socket.receive_json() == 7

    assert actual.status_code == expected.status_code == 200
    assert actual.json() == expected.json() == 7
    assert (
        schema["paths"][path]["get"]["parameters"]
        == native_schema["paths"][path]["get"]["parameters"]
    )
