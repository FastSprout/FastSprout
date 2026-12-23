from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, Request, WebSocket
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import Depends as ActionDepends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.versioned import VersionedFastAPI
from fastsprout.modular import Facade, Module


async def principal() -> str:
    return "original"


async def replacement() -> str:
    return "replacement"


type ActionArgument[T] = Annotated[T, ActionDepends(principal)]
type ActionPrincipal = ActionArgument[str]
type NativePrincipal = Annotated[str, Depends(principal)]
type GenericPrincipal[T] = Annotated[T, Depends(principal)]
type SpecializedPrincipal = GenericPrincipal[str]


@pytest.mark.asyncio
async def test_aliased_dependencies_keep_their_own_override_provider() -> None:
    @rest.query
    async def exposed_owners(
        action: ActionPrincipal, native: NativePrincipal
    ) -> list[str]:
        return [action, native]

    class Public(Facade):
        owners: Callable[..., Awaitable[list[str]]] = exposed_owners

    api = Rest()
    module = Module(Public)
    api.include(module)
    app = api.asgi(Boot(api))
    app.dependency_overrides[principal] = replacement
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/owners")

    assert response.json() == ["original", "replacement"]
    async with module as public:
        invoke = public.owners
        assert await invoke(native="explicit") == ["original", "explicit"]


def test_alias_of_native_dependency_is_injected_and_overridden() -> None:
    @rest.query
    async def exposed_token(value: SpecializedPrincipal, item_id: int) -> str:
        return f"{value}:{item_id}"

    class Public(Facade):
        token: Callable[..., Awaitable[str]] = exposed_token

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    with TestClient(app) as client:
        assert client.get("/api/public/v0/token/7").json() == "original:7"
        app.dependency_overrides[principal] = replacement
        assert client.get("/api/public/v0/token/7").json() == "replacement:7"
        schema = client.get("/api/public/v0/openapi.json").json()

    parameters = schema["paths"]["/token/{item_id}"]["get"]["parameters"]
    assert [(p["name"], p["in"]) for p in parameters] == [("item_id", "path")]


def test_versioned_app_accepts_overrides_before_parent_is_attached() -> None:
    app = VersionedFastAPI()
    app.dependency_overrides[principal] = replacement
    assert app.dependency_overrides[principal] is replacement


@pytest.mark.asyncio
@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("replace_mapping", [False, True])
async def test_request_app_can_update_dependency_overrides(
    native: bool, replace_mapping: bool
) -> None:
    async def handle_configure(request: Request) -> None:
        if replace_mapping:
            request.app.dependency_overrides = {principal: replacement}
        else:
            request.app.dependency_overrides[principal] = replacement

    async def handle_user(value: Annotated[str, Depends(principal)]) -> str:
        return value

    class Public(Facade):
        configure = rest.post("/configure")(handle_configure)
        user = rest.get("/user")(handle_user)

    api = Rest()
    api.include(Module(Public))
    app = FastAPI() if native else api.asgi(Boot(api))
    if native:
        app.post("/configure")(handle_configure)
        app.get("/user")(handle_user)
    prefix = "" if native else "/api/public/v0"

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        assert (await client.get(f"{prefix}/user")).json() == "original"
        assert (await client.post(f"{prefix}/configure")).status_code == 200
        assert (await client.get(f"{prefix}/user")).json() == "replacement"


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("replace_mapping", [False, True])
def test_websocket_app_can_update_dependency_overrides(
    native: bool, replace_mapping: bool
) -> None:
    async def handle_configure(socket: WebSocket) -> None:
        if replace_mapping:
            socket.app.dependency_overrides = {principal: replacement}
        else:
            socket.app.dependency_overrides[principal] = replacement
        await socket.accept()
        await socket.close()

    async def handle_user(
        socket: WebSocket, value: Annotated[str, Depends(principal)]
    ) -> None:
        await socket.accept()
        await socket.send_text(value)
        await socket.close()

    class Public(Facade):
        configure = rest.websocket("/configure")(handle_configure)
        user = rest.websocket("/user")(handle_user)

    api = Rest()
    api.include(Module(Public))
    app = FastAPI() if native else api.asgi(Boot(api))
    if native:
        app.websocket("/configure")(handle_configure)
        app.websocket("/user")(handle_user)
    prefix = "" if native else "/api/public/v0"

    with TestClient(app) as client:
        with client.websocket_connect(f"{prefix}/configure"):
            pass
        with client.websocket_connect(f"{prefix}/user") as socket:
            assert socket.receive_text() == "replacement"


@pytest.mark.asyncio
@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("enabled", [False, True])
async def test_custom_dependency_override_provider(
    native: bool, enabled: bool
) -> None:
    async def handle_user(value: Annotated[str, Depends(principal)]) -> str:
        return value

    class Public(Facade):
        user = rest.get("/user")(handle_user)

    api = Rest()
    api.include(Module(Public))
    app = FastAPI() if native else api.asgi(Boot(api))
    provider = FastAPI()
    provider.dependency_overrides[principal] = replacement
    app.router.dependency_overrides_provider = provider if enabled else None
    app.dependency_overrides[principal] = replacement
    if native:
        app.get("/user")(handle_user)
    path = "/user" if native else "/api/public/v0/user"

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get(path)
    assert response.json() == ("replacement" if enabled else "original")


@pytest.mark.parametrize("native", [False, True])
def test_websocket_custom_dependency_override_provider(native: bool) -> None:
    async def handle(
        socket: WebSocket, value: Annotated[str, Depends(principal)]
    ) -> None:
        await socket.accept()
        await socket.send_text(value)

    class Public(Facade):
        socket = rest.websocket("/socket")(handle)

    api = Rest()
    api.include(Module(Public))
    app = FastAPI() if native else api.asgi(Boot(api))
    provider = FastAPI()
    provider.dependency_overrides[principal] = replacement
    app.router.dependency_overrides_provider = provider
    if native:
        app.websocket("/socket")(handle)
    path = "/socket" if native else "/api/public/v0/socket"

    with TestClient(app) as client, client.websocket_connect(path) as socket:
        assert socket.receive_text() == "replacement"
