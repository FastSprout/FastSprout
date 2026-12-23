"""Validate request-dependent fields in nested actions."""

from typing import Annotated

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, Schema, dataclass
from fastsprout.interfaces.rest import Request, Rest, WebSocket, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


@pytest.mark.parametrize(
    ("query", "status", "expected"),
    [({}, 422, None), ({"required": "7"}, 200, "7")],
)
async def test_nested_request_override_validates_its_inputs(
    query: dict[str, str], status: int, expected: str | None
) -> None:
    # given
    async def audit(request: Request) -> str:
        return request.headers["x-token"]

    async def override(required: int) -> str:
        return str(required)

    class ValueSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        field = Depends(audit)

        @rest.query
        async def inner(self) -> ValueSchema:
            return ValueSchema(value=self.field)

        @rest.query
        async def outer(self) -> ValueSchema:
            app.dependency_overrides[audit] = override
            return await self.inner()

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        response = await client.get(
            "/api/catalog/v0/prices/outer",
            headers={"x-token": "value"},
            params=query,
        )

    # then
    assert response.status_code == status
    assert response.json().get("value") == expected


def test_nested_websocket_override_closes_on_validation_error() -> None:
    # given
    async def audit(socket: WebSocket) -> str:
        return socket.headers["x-token"]

    async def override(required: int) -> str:
        return str(required)

    @dataclass
    class ConnectionSchema(Schema):
        socket: WebSocket

    class ValueSchema(BaseSchema):
        value: str

    @rest
    class ChatService:
        field = Depends(audit)

        @action
        async def inner(self) -> ValueSchema:
            return ValueSchema(value=self.field)

        @rest.websocket()
        async def chat(
            self, connection: Annotated[ConnectionSchema, Depends()]
        ) -> None:
            socket = connection.socket
            await socket.accept()
            app.dependency_overrides[audit] = override
            await socket.send_text((await self.inner()).value)

    class Catalog(Facade):
        chat: ChatService

    api = Rest()
    api.include(Module(Catalog))
    app = api.asgi(Boot(api))

    # when
    with TestClient(app) as client:
        with client.websocket_connect(
            "/api/catalog/v0/chat/chat", headers={"x-token": "value"}
        ) as socket:
            with pytest.raises(WebSocketDisconnect) as error:
                socket.receive_text()

    # then
    assert error.value.code == 1008
