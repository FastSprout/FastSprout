from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import Depends as NativeDepends
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.testclient import TestClient

from fastsprout.boot import Boot
from fastsprout.core import Depends, FastSproutError, Schema, dataclass
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@dataclass
class ChatConnectionSchema(Schema):
    websocket: WebSocket


@pytest.mark.asyncio
async def test_duplicate_websocket_routes_fail_startup() -> None:
    @rest.websocket("/chat/{room}")
    async def exposed_chat(websocket: WebSocket, room: str) -> None:
        await websocket.close()

    @rest.websocket("/chat/{name}")
    async def exposed_other(websocket: WebSocket, name: str) -> None:
        await websocket.close()

    class Public(Facade):
        chat: Callable[..., Awaitable[None]] = exposed_chat

        other: Callable[..., Awaitable[None]] = exposed_other

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    with pytest.raises(FastSproutError, match="Duplicate WebSocket route"):
        async with app.router.lifespan_context(app):
            pass


@pytest.mark.asyncio
async def test_websocket_and_http_binding_on_one_action_is_rejected() -> None:
    @rest.websocket("/chat")
    async def exposed_chat(websocket: WebSocket) -> None:
        await websocket.close()

    class Public(Facade):
        chat: Callable[..., Awaitable[None]] = exposed_chat

        chat = rest.get("/chat")(chat)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    with pytest.raises(FastSproutError, match="Incompatible REST decorators"):
        async with app.router.lifespan_context(app):
            pass


def test_websocket_action_in_a_group() -> None:
    @rest
    class ChatService:
        @rest.websocket()
        async def messages(
            self, connection: Annotated[ChatConnectionSchema, NativeDepends()]
        ) -> None:
            websocket = connection.websocket
            await websocket.accept()
            await websocket.send_text("hello")
            await websocket.close()

    class Public(Facade):
        chat: ChatService

        def __init__(self, chat: ChatService = Depends()) -> None:
            self.chat = chat

    api = Rest()
    api.include(Module(Public))
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect("/api/public/v0/chat") as websocket:
            assert websocket.receive_text() == "hello"


def test_websocket_is_not_used_as_a_generated_path_key() -> None:
    @rest.websocket()
    async def exposed_chat(websocket: WebSocket, room: int) -> None:
        await websocket.accept()
        await websocket.send_text(str(room))
        await websocket.close()

    class Public(Facade):
        chat: Callable[..., Awaitable[None]] = exposed_chat

    api = Rest()
    api.include(Module(Public))
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect("/api/public/v0/chat/42") as websocket:
            assert websocket.receive_text() == "42"


def test_disconnect_releases_websocket_action_dependencies() -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        try:
            yield 3
        finally:
            events.append("closed")

    @rest.websocket()
    async def exposed_chat(
        websocket: WebSocket, value: int = Depends(resource)
    ) -> None:
        await websocket.accept()
        await websocket.send_text(str(value))
        try:
            await websocket.receive_text()
        except WebSocketDisconnect:
            events.append("disconnected")

    class Public(Facade):
        chat: Callable[..., Awaitable[None]] = exposed_chat

    api = Rest()
    api.include(Module(Public))
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect("/api/public/v0/chat") as websocket:
            assert websocket.receive_text() == "3"

    assert events == ["disconnected", "closed"]
