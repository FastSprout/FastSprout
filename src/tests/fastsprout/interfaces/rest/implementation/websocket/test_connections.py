from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import Depends as FastAPIDepends
from fastapi import Header, WebSocket, WebSocketDisconnect, WebSocketException
from fastapi.testclient import TestClient
from pydantic_settings import BaseSettings

from fastsprout.boot import Boot
from fastsprout.core import Depends, Schema, dataclass
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@dataclass
class ConnectionSchema(Schema):
    websocket: WebSocket


@dataclass
class RoomConnectionSchema(Schema):
    websocket: WebSocket
    room: str
    user: Annotated[str, Header()]


def test_native_websocket_runs_action_with_dependencies() -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    @rest.websocket("/chat/{room}")
    async def exposed_chat(
        websocket: WebSocket,
        room: str,
        user: Annotated[str, Header()],
        number: int = Depends(resource),
    ) -> None:
        await websocket.accept()
        message = await websocket.receive_text()
        await websocket.send_text(f"{room}:{user}:{number}:{message}")
        await websocket.close()

    class Public(Facade):
        chat: Callable[..., Awaitable[None]] = exposed_chat

    api = Rest(prefix="/service")
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    with TestClient(app) as client:
        with client.websocket_connect(
            "/service/public/v0/chat/room", headers={"user": "alice"}
        ) as websocket:
            websocket.send_text("hello")
            assert websocket.receive_text() == "room:alice:3:hello"

    assert events == ["open", "close"]


def test_native_websocket_subprotocol_and_binary_messages() -> None:
    @rest.websocket("/binary")
    async def exposed_binary(websocket: WebSocket) -> None:
        await websocket.accept(subprotocol="binary.v1")
        data = await websocket.receive_bytes()
        await websocket.send_bytes(data[::-1])
        await websocket.close(code=1000)

    class Public(Facade):
        binary: Callable[..., Awaitable[None]] = exposed_binary

    api = Rest()
    api.include(Module(Public))
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect(
            "/api/public/v0/binary", subprotocols=["binary.v1"]
        ) as websocket:
            assert websocket.accepted_subprotocol == "binary.v1"
            websocket.send_bytes(b"abc")
            assert websocket.receive_bytes() == b"cba"
            with pytest.raises(WebSocketDisconnect) as closed:
                websocket.receive_bytes()
            assert closed.value.code == 1000


def test_class_websockets_use_module_settings_and_close_dependencies() -> None:
    events: list[str] = []

    class Settings(BaseSettings):
        value: int

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    @rest
    class ParentService:
        @rest.websocket("/first/{room}")
        @classmethod
        async def first(
            cls,
            connection: Annotated[RoomConnectionSchema, FastAPIDepends()],
            settings: Settings = Depends(),
            value: int = Depends(resource),
        ) -> None:
            websocket = connection.websocket
            await websocket.accept()
            await websocket.send_text(
                f"{cls.__name__}:{connection.room}:{connection.user}:{settings.value}:{value}"
            )
            await websocket.close()

        @classmethod
        @rest.websocket("/second")
        async def second(
            cls,
            connection: Annotated[ConnectionSchema, FastAPIDepends()],
            settings: Settings = Depends(),
        ) -> None:
            websocket = connection.websocket
            await websocket.accept()
            await websocket.send_text(f"{cls.__name__}:{settings.value}")
            await websocket.close()

    class PublicService(ParentService):
        pass

    class Gateway(Facade):
        sockets: PublicService

    api = Rest()
    api.include(Module(Gateway, Settings(value=7)))
    app = api.asgi(Boot(api))

    with TestClient(app) as client:
        with client.websocket_connect(
            "/api/gateway/v0/first/lobby", headers={"user": "alice"}
        ) as websocket:
            assert websocket.receive_text() == "PublicService:lobby:alice:7:3"
        with client.websocket_connect("/api/gateway/v0/second") as websocket:
            assert websocket.receive_text() == "PublicService:7"

    assert events == ["open", "close"]


def test_websocket_uses_replaced_fastapi_dependency_overrides() -> None:
    async def principal() -> str:
        return "original"

    async def replacement() -> str:
        return "replacement"

    @rest.websocket("/chat")
    async def exposed_chat(
        websocket: WebSocket,
        user: Annotated[str, FastAPIDepends(principal)],
    ) -> None:
        await websocket.accept()
        await websocket.send_text(user)
        await websocket.close()

    class Public(Facade):
        chat: Callable[..., Awaitable[None]] = exposed_chat

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    with TestClient(app) as client:
        app.dependency_overrides = {principal: replacement}
        with client.websocket_connect("/api/public/v0/chat") as websocket:
            assert websocket.receive_text() == "replacement"


def test_websocket_enforces_global_fastapi_dependencies() -> None:
    async def require_token(token: Annotated[str, Header()]) -> None:
        if token != "secret":
            raise WebSocketException(code=1008)

    @rest.websocket("/chat")
    async def exposed_chat(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.send_text("ready")
        await websocket.close()

    class Public(Facade):
        chat: Callable[..., Awaitable[None]] = exposed_chat

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.dependencies.append(FastAPIDepends(require_token))

    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect) as missing:
            with client.websocket_connect("/api/public/v0/chat"):
                pass
        with pytest.raises(WebSocketDisconnect) as wrong:
            with client.websocket_connect(
                "/api/public/v0/chat", headers={"token": "wrong"}
            ):
                pass
        with client.websocket_connect(
            "/api/public/v0/chat", headers={"token": "secret"}
        ) as websocket:
            message = websocket.receive_text()

    assert missing.value.code == wrong.value.code == 1008
    assert message == "ready"
