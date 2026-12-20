"""Close nested native request resources at the action boundary."""

from collections.abc import AsyncIterator, Callable, Iterator
from typing import Annotated

import pytest
from fastapi.testclient import TestClient

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, Schema, dataclass
from fastsprout.interfaces.rest import (
    HTTPException,
    Request,
    Rest,
    WebSocket,
    rest,
)
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class RequestResources:
    def __init__(self) -> None:
        self.events: list[str] = []

    def opening(self, request: Request) -> str:
        value = f"{request.headers['x-token']}-{len(self.events)}"
        self.events.append(f"open:{value}")
        return value

    async def async_provider(self, request: Request) -> AsyncIterator[str]:
        value = self.opening(request)
        try:
            yield value
        finally:
            self.events.append(f"close:{value}")

    def sync_provider(self, request: Request) -> Iterator[str]:
        value = self.opening(request)
        try:
            yield value
        finally:
            self.events.append(f"close:{value}")

    async def __call__(self, request: Request) -> AsyncIterator[str]:
        value = self.opening(request)
        try:
            yield value
        finally:
            self.events.append(f"close:{value}")


async def test_openapi_documents_request_dependency_field_errors() -> None:
    def authorize(request: Request) -> None:
        if request.headers.get("x-token") != "allowed":
            raise HTTPException(403)

    class ValueSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        authorization: None = Depends(authorize)

        @rest.query
        async def value(self) -> ValueSchema:
            return ValueSchema(value="ok")

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()
        denied = await client.get("/api/catalog/v0/prices")

    assert "403" in schema["paths"]["/prices"]["get"]["responses"]
    assert denied.status_code == 403


async def test_class_dependency_waits_for_request() -> None:
    requests: list[Request] = []

    class Audit:
        def __init__(self, request: Request) -> None:
            requests.append(request)
            self.value = request.headers["x-token"]

    class ValueSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        audit: Audit = Depends()

        @rest.query
        async def value(self) -> ValueSchema:
            return ValueSchema(value=self.audit.value)

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))
    async with TestRest(api.asgi(Boot(api))) as client:
        assert requests == []
        response = await client.get(
            "/api/catalog/v0/prices", headers={"x-token": "hello"}
        )

    assert response.json() == {"value": "hello"}
    assert len(requests) == 1


@pytest.mark.parametrize("kind", ["async", "sync", "callable"])
async def test_nested_yield_provider_lifetime(kind: str) -> None:
    # given
    resources = RequestResources()
    events = resources.events
    providers: dict[str, Callable[..., AsyncIterator[str] | Iterator[str]]] = {
        "async": resources.async_provider,
        "sync": resources.sync_provider,
        "callable": resources,
    }

    class ValuesSchema(BaseSchema):
        values: list[str]

    @rest
    class PricesService:
        field = Depends(providers[kind])

        @rest.query
        async def inner(self) -> ValuesSchema:
            return ValuesSchema(values=[self.field])

        @rest.query
        async def outer(self) -> ValuesSchema:
            before = self.field
            inner = await self.inner()
            events.append("outer-resumed")
            return ValuesSchema(values=[before, *inner.values, self.field])

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/prices/outer", headers={"x-token": "a"}
        )

    # then
    assert response.json() == {"values": ["a-0", "a-1", "a-0"]}
    assert events == [
        "open:a-0",
        "open:a-1",
        "close:a-1",
        "outer-resumed",
        "close:a-0",
    ]


def test_nested_websocket_field_lifetime() -> None:
    # given
    events: list[str] = []

    async def audit(socket: WebSocket) -> AsyncIterator[str]:
        value = f"{socket.headers['x-token']}-{len(events)}"
        events.append(f"open:{value}")
        try:
            yield value
        finally:
            events.append(f"close:{value}")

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
            inner = await self.inner()
            await socket.send_text(f"{self.field},{inner.value}")
            await socket.close()

    class Catalog(Facade):
        chat: ChatService

    api = Rest()
    api.include(Module(Catalog))

    # when
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect(
            "/api/catalog/v0/chat/chat", headers={"x-token": "a"}
        ) as socket:
            result = socket.receive_text()

    # then
    assert result == "a-0,a-1"
    assert events == ["open:a-0", "open:a-1", "close:a-1", "close:a-0"]
