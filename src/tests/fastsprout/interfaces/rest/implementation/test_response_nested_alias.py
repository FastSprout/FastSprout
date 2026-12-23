from collections.abc import Awaitable, Callable
from typing import cast

import pytest
from fastapi.responses import PlainTextResponse, Response
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

type MaybeNumber = Response | int
type Maybe[T] = Response | T
type NestedMaybe[T] = Maybe[T] | dict[str, T]
type NestedList[T] = Maybe[list[T]] | dict[str, T]
type OnlyResponses = Response | PlainTextResponse


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ["plain", "generic", "nested"])
async def test_union_with_nested_response_alias(kind: str) -> None:
    async def plain(mode: str = "number") -> MaybeNumber | dict[str, int]:
        return cast(
            MaybeNumber | dict[str, int],
            {
                "number": 3,
                "object": {"value": 3},
                "native": PlainTextResponse("ready"),
                "bad": "invalid",
                "bad_object": {"value": "invalid"},
            }[mode],
        )

    async def typed(mode: str = "number") -> Maybe[int] | dict[str, int]:
        return await plain(mode)

    async def nested(mode: str = "number") -> NestedMaybe[int]:
        return await plain(mode)

    class Public(Facade):
        value = rest.query(
            {"plain": plain, "generic": typed, "nested": nested}[kind]
        )

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        number = await client.get("/api/public/v0/value")
        data = await client.get(
            "/api/public/v0/value", params={"mode": "object"}
        )
        native = await client.get(
            "/api/public/v0/value", params={"mode": "native"}
        )
        invalid = await client.get(
            "/api/public/v0/value", params={"mode": "bad"}
        )
        invalid_object = await client.get(
            "/api/public/v0/value", params={"mode": "bad_object"}
        )
        schema = await client.get("/api/public/v0/openapi.json")

    assert number.json() == 3
    assert data.json() == {"value": 3}
    assert native.text == "ready"
    assert invalid.status_code == 500
    assert invalid_object.status_code == 500
    assert schema.status_code == 200


@pytest.mark.asyncio
async def test_nested_alias_specializes_transformed_type_parameters() -> None:
    @rest.query
    async def exposed_values(invalid: bool = False) -> NestedList[int]:
        return cast(list[int], ["bad"] if invalid else [3])

    class Public(Facade):
        values: Callable[..., Awaitable[NestedList[int]]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        valid = await client.get("/api/public/v0/values")
        invalid = await client.get(
            "/api/public/v0/values", params={"invalid": "true"}
        )
        schema = await client.get("/api/public/v0/openapi.json")

    assert valid.json() == [3]
    assert invalid.status_code == 500
    assert schema.status_code == 200


@pytest.mark.asyncio
async def test_nested_alias_specializations_are_independent() -> None:
    @rest.query
    async def exposed_number(
        invalid: bool = False,
    ) -> Maybe[int] | dict[str, int]:
        return cast(int, "bad") if invalid else 3

    @rest.query
    async def exposed_text(
        invalid: bool = False,
    ) -> Maybe[str] | dict[str, str]:
        return cast(str, 3) if invalid else "hello"

    class Public(Facade):
        number: Callable[..., Awaitable[Maybe[int] | dict[str, int]]] = (
            exposed_number
        )

        text: Callable[..., Awaitable[Maybe[str] | dict[str, str]]] = (
            exposed_text
        )

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        number = await client.get("/api/public/v0/number")
        text = await client.get("/api/public/v0/text")
        invalid_number = await client.get(
            "/api/public/v0/number", params={"invalid": "true"}
        )
        invalid_text = await client.get(
            "/api/public/v0/text", params={"invalid": "true"}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert number.json() == 3
    assert text.json() == "hello"
    assert invalid_number.status_code == invalid_text.status_code == 500
    schemas = schema["components"]["schemas"]
    assert any(value.get("type") == "integer" for value in schemas.values())
    assert any(value.get("type") == "string" for value in schemas.values())


@pytest.mark.asyncio
async def test_union_alias_containing_only_responses_keeps_data_validation() -> (
    None
):
    @rest.query
    async def exposed_item(
        raw: bool = False, invalid: bool = False
    ) -> OnlyResponses | dict[str, int]:
        if raw:
            return PlainTextResponse("ready")
        return cast(dict[str, int], {"value": "bad" if invalid else 3})

    class Public(Facade):
        item: Callable[..., Awaitable[OnlyResponses | dict[str, int]]] = (
            exposed_item
        )

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        data = await client.get("/api/public/v0/item")
        raw = await client.get("/api/public/v0/item", params={"raw": "true"})
        invalid = await client.get(
            "/api/public/v0/item", params={"invalid": "true"}
        )

    assert data.json() == {"value": 3}
    assert raw.text == "ready"
    assert invalid.status_code == 500
