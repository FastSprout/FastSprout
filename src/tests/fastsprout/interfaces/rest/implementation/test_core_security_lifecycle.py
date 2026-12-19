"""Core security dependencies retain caching and resource lifetimes."""

from collections.abc import AsyncIterator
from typing import Annotated

import pytest
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, DependencyInjector, Depends
from fastsprout.interfaces.rest import Request, Rest, Security, WebSocket, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestClient, TestRest


class ProfileSchema(BaseSchema):
    username: str


basic = HTTPBasic()
events: list[str] = []
injectors: list[DependencyInjector] = []
calls: list[int] = []


def configure(injector: DependencyInjector) -> None:
    injectors.append(injector)


async def resource(request: Request) -> AsyncIterator[str]:
    events.append("open")
    try:
        yield request.headers["X-Label"]
    finally:
        events.append("close")


async def guarded(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    first: str = Depends(resource),
    second: str = Depends(resource),
) -> ProfileSchema:
    return ProfileSchema(username=f"{first}/{second}/{credentials.username}")


async def native_guard(
    first: Annotated[str, Depends(resource)],
    second: Annotated[str, Depends(resource)],
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
) -> ProfileSchema:
    return ProfileSchema(username=f"{first}/{second}/{credentials.username}")


async def uncached_guard(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    first: str = Depends(resource, use_cache=False),
    second: str = Depends(resource),
) -> ProfileSchema:
    return ProfileSchema(username=f"{first}/{second}/{credentials.username}")


async def stream_guard(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
) -> AsyncIterator[ProfileSchema]:
    events.append("stream open")
    try:
        yield ProfileSchema(username=credentials.username)
    finally:
        events.append("stream close")


async def socket_auth(websocket: WebSocket) -> ProfileSchema:
    return ProfileSchema(username=websocket.headers["X-User"])


async def socket_guard(
    user: Annotated[ProfileSchema, Security(socket_auth)],
) -> ProfileSchema:
    return user


async def counter_guard(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
) -> ProfileSchema:
    calls.append(int(bool(credentials.username)))
    return ProfileSchema(username=str(len(calls)))


@rest.get("/cached")
async def cached(
    value: Annotated[ProfileSchema, Depends(guarded)],
) -> ProfileSchema:
    return value


@rest.get("/uncached")
async def uncached(
    value: Annotated[ProfileSchema, Depends(uncached_guard)],
) -> ProfileSchema:
    return value


@rest.get("/stream")
async def stream(
    value: Annotated[ProfileSchema, Depends(stream_guard)],
) -> AsyncIterator[ProfileSchema]:
    events.append(f"stream {value.username}")
    yield value


@rest.get("/core-cache")
async def core_cache(
    first: Annotated[ProfileSchema, Depends(counter_guard, use_cache=False)],
    second: Annotated[ProfileSchema, Depends(counter_guard)],
) -> ProfileSchema:
    return ProfileSchema(username=f"{first.username}/{second.username}")


@rest.get("/native-stream")
async def native_stream(
    value: Annotated[ProfileSchema, Security(native_guard)],
) -> AsyncIterator[ProfileSchema]:
    events.append("stream")
    yield value


@rest.websocket("/chat")
async def chat(
    websocket: WebSocket, user: Annotated[ProfileSchema, Depends(socket_guard)]
) -> None:
    await websocket.accept()
    await websocket.send_text(user.username)
    await websocket.close()


class CatalogFacade(Facade): ...


@pytest.mark.asyncio
async def test_core_security_resources_are_cached_and_closed() -> None:
    # given
    api = Rest()
    api.include(Module(CatalogFacade, configure=configure))
    events.clear()

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        headers = {"X-Label": "module"}
        first = await client.get(
            "/api/catalog/v0/cached", headers=headers, auth=("Ada", "secret")
        )
        cached_events = events.copy()
        events.clear()
        second = await client.get(
            "/api/catalog/v0/uncached", headers=headers, auth=("Ada", "secret")
        )
        uncached_events = events.copy()
        events.clear()
        streamed = await client.get(
            "/api/catalog/v0/stream", auth=("Ada", "secret")
        )
        stream_events = events.copy()

    # then
    assert first.json() == second.json() == {"username": "module/module/Ada"}
    assert cached_events == ["open", "close"]
    assert uncached_events == ["open", "open", "close", "close"]
    assert streamed.status_code == 200
    assert stream_events == ["stream open", "stream Ada", "stream close"]


@pytest.mark.asyncio
async def test_uncached_core_dependency_does_not_fill_cache() -> None:
    # given
    async def override() -> ProfileSchema:
        calls.append(1)
        return ProfileSchema(username=str(len(calls)))

    api = Rest()
    api.include(Module(CatalogFacade, configure=configure))
    calls.clear()

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        path = "/api/catalog/v0/core-cache"
        original = await client.get(path, auth=("Ada", "secret"))
        original_calls = calls.copy()
        calls.clear()
        injectors[-1].dependency_overrides[counter_guard] = override
        replaced = await client.get(path)
        replacement_calls = calls.copy()

    # then
    assert original.json() == replaced.json() == {"username": "1/2"}
    assert original_calls == replacement_calls == [1, 1]


def test_core_security_receives_websocket() -> None:
    # given
    api = Rest()
    api.include(Module(CatalogFacade))

    # when
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect(
            "/api/catalog/v0/chat", headers={"X-User": "Ada"}
        ) as websocket:
            message = websocket.receive_text()

    # then
    assert message == "Ada"


@pytest.mark.asyncio
async def test_core_resources_inside_native_security_close_on_rejection_and_stream() -> (
    None
):
    api = Rest()
    api.include(Module(CatalogFacade))
    events.clear()
    async with TestRest(api.asgi(Boot(api))) as client:
        path = "/api/catalog/v0/native-stream"
        headers = {"X-Label": "module"}
        denied = await client.get(path, headers=headers)
        rejected_events = events.copy()
        events.clear()
        response = await client.get(
            path, headers=headers, auth=("Ada", "secret")
        )
    assert denied.status_code == 401
    assert rejected_events == ["open", "close"]
    assert response.content == b'{"username":"module/module/Ada"}\n'
    assert events == ["open", "stream", "close"]
