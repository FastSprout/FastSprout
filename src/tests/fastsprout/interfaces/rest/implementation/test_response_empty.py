from collections.abc import Awaitable, Callable

import pytest
from fastapi.responses import Response
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

type NullableResponse[T] = Response | T
type NestedNullable[T] = NullableResponse[T]
type Empty = None
type Identity[T] = T


@pytest.mark.asyncio
async def test_no_content_accepts_response_or_none() -> None:
    @rest.delete("/item", status_code="HTTP_204_NO_CONTENT")
    async def exposed_delete(explicit: bool = False) -> Response | None:
        return Response(status_code=204) if explicit else None

    @rest.get("/value")
    async def exposed_value() -> Response | None:
        return None

    @rest.delete("/nested", status_code="HTTP_204_NO_CONTENT")
    async def exposed_nested() -> NestedNullable[None]:
        return None

    @rest.delete("/aliased", status_code="HTTP_204_NO_CONTENT")
    async def exposed_aliased() -> NestedNullable[Empty]:
        return None

    class Public(Facade):
        delete: Callable[..., Awaitable[Response | None]] = exposed_delete

        value: Callable[..., Awaitable[Response | None]] = exposed_value

        nested: Callable[..., Awaitable[NestedNullable[None]]] = exposed_nested

        aliased: Callable[..., Awaitable[NestedNullable[Empty]]] = (
            exposed_aliased
        )

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        automatic = await client.delete("/api/public/v0/item")
        explicit = await client.delete("/api/public/v0/item?explicit=true")
        value = await client.get("/api/public/v0/value")
        nested = await client.delete("/api/public/v0/nested")
        aliased = await client.delete("/api/public/v0/aliased")
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    assert automatic.status_code == explicit.status_code == 204
    assert automatic.content == explicit.content == b""
    assert value.status_code == 200 and value.json() is None
    assert nested.status_code == 204 and not nested.content
    assert aliased.status_code == 204 and not aliased.content
    assert (
        "content" not in schema["paths"]["/item"]["delete"]["responses"]["204"]
    )
    content = schema["paths"]["/value"]["get"]["responses"]["200"]["content"]
    assert content["application/json"]["schema"]["type"] == "null"


@pytest.mark.asyncio
async def test_no_content_accepts_wrapped_response_or_none() -> None:
    @rest.delete("/wrapped", status_code="HTTP_204_NO_CONTENT")
    async def exposed_wrapped() -> Identity[Response | None]:
        return None

    class Public(Facade):
        wrapped: Callable[..., Awaitable[Identity[Response | None]]] = (
            exposed_wrapped
        )

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.delete("/api/public/v0/wrapped")
    assert response.status_code == 204
    assert response.content == b""
