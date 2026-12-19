"""Security added through a Core override after REST startup."""

from collections.abc import AsyncIterator
from typing import Annotated

import pytest
from fastapi import Depends as NativeDepends
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, DependencyInjector, Depends
from fastsprout.interfaces.rest import Request, Rest, Security, WebSocket, rest
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestClient, TestRest


class CatalogSettings(BaseSettings):
    label: str = "default"


class ProfileSchema(BaseSchema):
    username: str


basic = HTTPBasic()
injectors: list[DependencyInjector] = []
calls: list[str] = []
events: list[str] = []


async def original() -> ProfileSchema:
    calls.append("original")
    return ProfileSchema(username=str(len(calls)))


async def request_original(request: Request) -> ProfileSchema:
    return ProfileSchema(username=request.headers["X-Original"])


async def secured(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    settings: CatalogSettings = Depends(),
) -> ProfileSchema:
    calls.append("secured")
    return ProfileSchema(username=f"{settings.label}/{credentials.username}")


async def nested(
    value: Annotated[ProfileSchema, Depends(original)],
) -> ProfileSchema:
    return value


async def guarded(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    value: Annotated[ProfileSchema, Depends(original)],
) -> ProfileSchema:
    return value


async def resource() -> AsyncIterator[int]:
    events.append("open")
    try:
        yield 7
    finally:
        events.append("close")


async def socket_user(websocket: WebSocket) -> ProfileSchema:
    return ProfileSchema(username=websocket.headers["X-User"])


async def socket_secured(
    user: Annotated[ProfileSchema, Security(socket_user)],
) -> ProfileSchema:
    return user


def configure(injector: DependencyInjector) -> None:
    injectors.append(injector)


def configure_security(injector: DependencyInjector) -> None:
    injector.dependency_overrides[original] = secured


@rest.get("/profile")
async def profile(
    value: Annotated[ProfileSchema, Depends(original)],
) -> ProfileSchema:
    return value


@rest.get("/nested")
async def nested_profile(
    value: Annotated[ProfileSchema, Depends(nested)],
) -> ProfileSchema:
    return value


@rest.get("/request")
async def request_profile(
    value: Annotated[ProfileSchema, Depends(request_original)],
) -> ProfileSchema:
    return value


@rest.get("/shared")
async def shared_profile(
    first: Annotated[ProfileSchema, Depends(original)],
    second: Annotated[ProfileSchema, Depends(guarded)],
) -> ProfileSchema:
    return ProfileSchema(username=f"{first.username}/{second.username}")


@rest.get("/mixed")
async def mixed_profile(
    core: Annotated[ProfileSchema, Depends(original)],
    native: Annotated[ProfileSchema, NativeDepends(original)],
) -> ProfileSchema:
    return ProfileSchema(username=f"{core.username}/{native.username}")


@rest.get("/uncached")
async def uncached_profile(
    first: Annotated[ProfileSchema, Depends(original, use_cache=False)],
    second: Annotated[ProfileSchema, Depends(original)],
) -> ProfileSchema:
    return ProfileSchema(username=f"{first.username}/{second.username}")


@rest.get("/stream")
async def stream_profile(
    first: Annotated[int, Depends(resource)],
    second: Annotated[ProfileSchema, Depends(original)],
    /,
) -> AsyncIterator[str]:
    events.append("stream")
    yield f"{first}/{second.username}"


@rest.websocket("/chat")
async def chat(
    websocket: WebSocket, value: Annotated[ProfileSchema, Depends(original)]
) -> None:
    await websocket.accept()
    await websocket.send_text(value.username)
    await websocket.close()


class CatalogFacade(Facade): ...


def application() -> Rest:
    api = Rest()
    api.include(
        Module(
            CatalogFacade, CatalogSettings(label="module"), configure=configure
        )
    )
    return api


@pytest.mark.asyncio
async def test_nested_override_at_startup_documents_security() -> None:
    api = Rest()
    events.clear()
    api.include(
        Module(
            CatalogFacade,
            CatalogSettings(label="module"),
            configure=configure_security,
        )
    )
    async with TestRest(api.asgi(Boot(api))) as client:
        denied = await client.get("/api/catalog/v0/nested")
        accepted = await client.get(
            "/api/catalog/v0/nested", auth=("Ada", "secret")
        )
        stream = await client.get(
            "/api/catalog/v0/stream", auth=("Ada", "secret")
        )
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()
    assert denied.status_code == 401
    assert accepted.json() == {"username": "module/Ada"}
    assert stream.content == b'"7/module/Ada"\n'
    assert events == ["open", "stream", "close"]
    assert schema["paths"]["/nested"]["get"]["security"] == [{"HTTPBasic": []}]


@pytest.mark.asyncio
async def test_late_security_override_and_restoration() -> None:
    api = application()
    calls.clear()
    async with TestRest(api.asgi(Boot(api))) as client:
        prefix = "/api/catalog/v0"
        initial = await client.get(f"{prefix}/profile")
        injectors[-1].dependency_overrides[original] = secured
        denied = await client.get(f"{prefix}/profile")
        direct = await client.get(f"{prefix}/profile", auth=("Ada", "secret"))
        indirect = await client.get(f"{prefix}/nested", auth=("Ada", "secret"))
        schema = (await client.get(f"{prefix}/openapi.json")).json()
        injectors[-1].dependency_overrides[request_original] = secured
        request = await client.get(f"{prefix}/request", auth=("Ada", "secret"))
        del injectors[-1].dependency_overrides[original]
        restored = await client.get(f"{prefix}/profile")
    assert initial.json() == {"username": "1"}
    assert denied.status_code == 401
    assert (
        direct.json()
        == indirect.json()
        == request.json()
        == {"username": "module/Ada"}
    )
    assert restored.json()["username"].isdigit()
    assert "security" not in schema["paths"]["/profile"]["get"]


@pytest.mark.asyncio
async def test_late_security_shares_cache_and_keeps_stream_resources() -> None:
    api = application()
    calls.clear()
    events.clear()
    async with TestRest(api.asgi(Boot(api))) as client:
        injectors[-1].dependency_overrides[original] = secured
        shared = await client.get(
            "/api/catalog/v0/shared", auth=("Ada", "secret")
        )
        shared_calls = calls.copy()
        calls.clear()
        uncached = await client.get(
            "/api/catalog/v0/uncached", auth=("Ada", "secret")
        )
        uncached_calls = calls.copy()
        stream = await client.get(
            "/api/catalog/v0/stream", auth=("Ada", "secret")
        )
    assert uncached.json() == {"username": "module/Ada/module/Ada"}
    assert uncached_calls == ["secured", "secured"]
    assert shared.json() == {"username": "module/Ada/module/Ada"}
    assert shared_calls == ["secured"]
    assert stream.content == b'"7/module/Ada"\n'
    assert events == ["open", "stream", "close"]


@pytest.mark.asyncio
async def test_core_and_native_overrides_remain_independent() -> None:
    def native_override() -> ProfileSchema:
        return ProfileSchema(username="native")

    api = application()
    app = api.asgi(Boot(api))
    app.dependency_overrides[original] = native_override
    async with TestRest(app) as client:
        injectors[-1].dependency_overrides[original] = secured
        response = await client.get(
            "/api/catalog/v0/mixed", auth=("Ada", "secret")
        )
        del injectors[-1].dependency_overrides[original]
        restored = await client.get("/api/catalog/v0/mixed")
    assert response.json() == {"username": "module/Ada/native"}
    assert restored.json()["username"].endswith("/native")


def test_late_security_for_websocket() -> None:
    api = application()
    calls.clear()
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect("/api/catalog/v0/chat") as websocket:
            assert websocket.receive_text() == "1"
        injectors[-1].dependency_overrides[original] = socket_secured
        with client.websocket_connect(
            "/api/catalog/v0/chat", headers={"X-User": "Ada"}
        ) as websocket:
            assert websocket.receive_text() == "Ada"
