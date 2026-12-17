from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, Request, WebSocket
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from starlette.requests import HTTPConnection
from starlette.routing import Route

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.path_validation import (
    validate_path,
)
from fastsprout.modular import Facade, Module


async def read(request: Request) -> int:
    return request.path_params["item_id"]


async def room_id(connection: HTTPConnection) -> int:
    return connection.path_params["room_id"]


async def room_connection(websocket: WebSocket) -> WebSocket:
    return websocket


async def connect(
    websocket: Annotated[WebSocket, Depends(room_connection)],
    value: Annotated[int, Depends(room_id)],
) -> None:
    await websocket.accept()
    await websocket.send_json(value)
    await websocket.close()


@rest.get("/items/{item_id:int}")
async def exposed_read(request: Request) -> int:
    return await read(request)


@rest.websocket("/rooms/{room_id:int}")
async def exposed_connect(
    websocket: Annotated[WebSocket, Depends(room_connection)],
    value: Annotated[int, Depends(room_id)],
) -> None:
    await connect(websocket, value)


class ConnectionPaths(Facade):
    read: Callable[..., Awaitable[int]] = exposed_read

    connect: Callable[..., Awaitable[None]] = exposed_connect


def test_native_connection_can_read_path_parameters() -> None:
    # given
    native = FastAPI()
    native.get("/items/{item_id:int}")(read)
    native.websocket("/rooms/{room_id:int}")(connect)
    api = Rest()
    api.include(Module(ConnectionPaths))

    # when
    with (
        TestClient(native) as reference,
        TestClient(api.asgi(Boot(api))) as client,
    ):
        expected = reference.get("/items/17")
        actual = client.get("/api/connection-paths/v0/items/17")
        with (
            reference.websocket_connect("/rooms/23") as expected_socket,
            client.websocket_connect(
                "/api/connection-paths/v0/rooms/23"
            ) as actual_socket,
        ):
            expected_room = expected_socket.receive_json()
            actual_room = actual_socket.receive_json()
        expected_docs = reference.get("/openapi.json").json()["paths"]
        actual_docs = client.get(
            "/api/connection-paths/v0/openapi.json"
        ).json()["paths"]

    # then
    assert actual.status_code == expected.status_code == 200
    assert actual.json() == expected.json() == 17
    assert actual_room == expected_room == 23
    assert actual_docs["/items/{item_id}"]["get"].get("parameters") == (
        expected_docs["/items/{item_id}"]["get"].get("parameters")
    )


def test_path_validation_rejects_non_fastapi_route() -> None:
    # given
    async def plain() -> None:
        pass

    route = Route("/", plain)

    # when
    with pytest.raises(FastSproutError) as error:
        validate_path(route)

    # then
    assert "did not create an API route" in str(error.value)


@pytest.mark.asyncio
async def test_path_parameters_can_be_declared_in_nested_dependencies() -> None:
    # given
    async def lookup(item_id: int) -> str:
        return f"item-{item_id}"

    async def item(value: Annotated[str, Depends(lookup)]) -> str:
        return value

    @rest.get("/items/{item_id}")
    async def exposed_read(value: Annotated[str, Depends(item)]) -> str:
        return value

    class Public(Facade):
        read: Callable[..., Awaitable[str]] = exposed_read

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
        response = await client.get("/api/public/v0/items/7")
        invalid = await client.get("/api/public/v0/items/nope")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert response.json() == "item-7"
    assert invalid.status_code == 422
    assert (
        schema["paths"]["/items/{item_id}"]["get"]["parameters"][0]["name"]
        == "item_id"
    )


def test_websocket_path_parameter_in_dependency() -> None:
    # given
    async def room(room_id: int) -> int:
        return room_id

    @rest.websocket("/rooms/{room_id}")
    async def exposed_connect(
        websocket: WebSocket, value: Annotated[int, Depends(room)]
    ) -> None:
        await websocket.accept()
        await websocket.send_json(value)
        await websocket.close()

    class Public(Facade):
        connect: Callable[..., Awaitable[None]] = exposed_connect

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    with (
        TestClient(app) as client,
        client.websocket_connect("/api/public/v0/rooms/7") as websocket,
    ):
        result = websocket.receive_json()

    # then
    assert result == 7


@pytest.mark.asyncio
async def test_path_parameter_in_route_dependency() -> None:
    # given
    seen: list[int] = []

    async def authorize(item_id: int) -> None:
        seen.append(item_id)

    @rest.get("/items/{item_id}", dependencies=[Depends(authorize)])
    async def exposed_read() -> bool:
        return True

    class Public(Facade):
        read: Callable[..., Awaitable[bool]] = exposed_read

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
        response = await client.get("/api/public/v0/items/7")

    # then
    assert response.json() is True
    assert seen == [7]
