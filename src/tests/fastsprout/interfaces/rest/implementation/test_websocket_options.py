from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import Depends, WebSocket, exceptions
from fastapi.params import Depends as DependencyMarker
from fastapi.testclient import TestClient
from starlette.responses import Response

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError, Schema, dataclass
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@dataclass
class ChatConnectionSchema(Schema):
    websocket: WebSocket


def test_websocket_rejects_unknown_options() -> None:
    with pytest.raises(FastSproutError, match="dependences"):
        rest.websocket("/chat", dependences=[])  # pyright: ignore[reportCallIssue]
    with pytest.raises(FastSproutError, match="dependences"):
        rest.websocket("/chat")(dependences=[])  # pyright: ignore[reportCallIssue]
    with pytest.raises(FastSproutError, match="status_code"):
        rest.websocket("/chat")(status_code="HTTP_200_OK")
    with pytest.raises(FastSproutError, match="response_class"):
        rest.websocket("/chat")(response_class=Response)


@pytest.mark.asyncio
async def test_invalid_websocket_input_reports_framework_error() -> None:
    class Invalid:
        pass

    @rest.websocket("/chat")
    async def exposed_chat(websocket: WebSocket, value: Invalid) -> None:
        await websocket.close()

    class Public(Facade):
        chat: Callable[..., Awaitable[None]] = exposed_chat

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    with pytest.raises(FastSproutError, match="WebSocket /chat") as caught:
        async with app.router.lifespan_context(app):
            pass
    assert isinstance(caught.value.__cause__, exceptions.FastAPIError)


def test_websocket_route_name_and_dependencies() -> None:
    calls: list[str] = []

    async def dependency() -> None:
        calls.append("called")

    @rest.websocket(
        "/chat",
        name="named-chat",
        dependencies=[Depends(dependency)],
    )
    async def exposed_chat(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.send_text(str(websocket.url_for("named-chat")))
        await websocket.close()

    class Public(Facade):
        chat: Callable[..., Awaitable[None]] = exposed_chat

    api = Rest()
    api.include(Module(Public))
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect("/api/public/v0/chat") as websocket:
            assert websocket.receive_text().endswith("/api/public/v0/chat")
    assert calls == ["called"]


@pytest.mark.parametrize("declared", [[], None])
def test_websocket_inherits_and_overrides_service_dependencies(
    declared: list[DependencyMarker] | None,
) -> None:
    calls: list[str] = []

    async def dependency() -> None:
        calls.append("inherited")

    @rest(dependencies=[Depends(dependency)])
    class ChatService:
        @rest.websocket(
            "/with", dependencies=[Depends(lambda: calls.append("local"))]
        )
        async def with_dependency(
            self, connection: Annotated[ChatConnectionSchema, Depends()]
        ) -> None:
            websocket = connection.websocket
            await websocket.accept()
            await websocket.close()

        @rest.websocket("/without", dependencies=declared)
        async def without_dependency(
            self, connection: Annotated[ChatConnectionSchema, Depends()]
        ) -> None:
            websocket = connection.websocket
            await websocket.accept()
            await websocket.close()

    class Public(Facade):
        chat: ChatService

        def __init__(self) -> None:
            self.chat = ChatService()

    api = Rest()
    api.include(Module(Public))
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect("/api/public/v0/with"):
            pass
        with client.websocket_connect("/api/public/v0/without"):
            pass
    assert calls == ["inherited", "local", "inherited"]
