from collections.abc import Awaitable, Callable

import pytest
from fastapi.responses import PlainTextResponse
from httpx import ASGITransport, AsyncClient
from pydantic import Field, RootModel

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Schema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.declaration import RouteOptions
from fastsprout.modular import Facade, Module


class SerializedItemSchema(BaseSchema):
    item_id: int = Field(serialization_alias="itemId")
    note: str | None = None
    count: int = 0


class MessageSchema(RootModel[str], Schema):
    pass


@pytest.mark.parametrize(
    "options",
    [
        {"response_model_include": {"item_id", "note"}},
        {"response_model_exclude": {"note"}},
        {"response_model_by_alias": False},
        {"response_model_exclude_unset": True},
        {"response_model_exclude_defaults": True},
        {"response_model_exclude_none": True},
    ],
)
@pytest.mark.asyncio
async def test_response_serialization_matches_fastapi(
    options: RouteOptions,
) -> None:
    async def item() -> SerializedItemSchema:
        return SerializedItemSchema(item_id=7)

    class Public(Facade):
        get = rest.query(**options)(item)

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.add_api_route("/native", item, methods=["GET"], **options)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        native = await client.get("/native")
        wrapped = await client.get("/api/public/v0/get")
    assert native.status_code == wrapped.status_code == 200
    assert wrapped.json() == native.json()


@pytest.mark.asyncio
async def test_query_sets_status_and_response_class() -> None:
    @rest.query(
        status_code="HTTP_202_ACCEPTED", response_class=PlainTextResponse
    )
    async def exposed_message() -> str:
        return "hello"

    class Public(Facade):
        message: Callable[..., Awaitable[str]] = exposed_message

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/message")
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    assert response.status_code == 202
    assert response.text == "hello"
    assert response.headers["content-type"].startswith("text/plain")
    assert "202" in schema["paths"]["/message"]["get"]["responses"]


@pytest.mark.asyncio
async def test_service_response_defaults_apply_to_action_overrides() -> None:
    @rest(status_code="HTTP_202_ACCEPTED", response_class=PlainTextResponse)
    class MessagesService:
        @rest.query(summary="Read message")
        async def message(self) -> MessageSchema:
            return MessageSchema("hello")

        @rest.get("/other", status_code="HTTP_201_CREATED")
        async def other(self) -> MessageSchema:
            return MessageSchema("other")

    class Public(Facade):
        messages: MessagesService

        def __init__(self) -> None:
            self.messages = MessagesService()

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        message = await client.get("/api/public/v0/messages/message")
        other = await client.get("/api/public/v0/other")
    assert message.status_code == 202
    assert message.text == "hello"
    assert other.status_code == 201
    assert other.text == "other"
    assert other.headers["content-type"].startswith("text/plain")


@pytest.mark.asyncio
async def test_query_options_combine_with_explicit_get_path() -> None:
    @rest.query(
        status_code="HTTP_202_ACCEPTED", response_class=PlainTextResponse
    )
    @rest.get("/custom")
    async def exposed_message() -> str:
        return "hello"

    class Public(Facade):
        message: Callable[..., Awaitable[str]] = exposed_message

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/custom")
    assert response.status_code == 202
    assert response.text == "hello"


@pytest.mark.asyncio
async def test_explicit_none_resets_service_response_defaults() -> None:
    @rest(status_code="HTTP_202_ACCEPTED", response_class=PlainTextResponse)
    class MessagesService:
        @rest.query(status_code=None, response_class=None)
        async def message(self) -> MessageSchema:
            return MessageSchema("hello")

        @rest.get("/other", status_code=None, response_class=None)
        async def other(self) -> MessageSchema:
            return MessageSchema("other")

    class Public(Facade):
        messages: MessagesService

        def __init__(self) -> None:
            self.messages = MessagesService()

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        message = await client.get("/api/public/v0/messages/message")
        other = await client.get("/api/public/v0/other")
    assert message.status_code == other.status_code == 200
    assert message.json() == "hello"
    assert other.json() == "other"
