from collections.abc import Awaitable, Callable
from typing import cast

import pytest
from fastapi.responses import PlainTextResponse, Response
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

from .aliases import (
    DataOrResponse,
    DescribedResult,
    GenericResult,
    NestedResult,
    ReversedResult,
    Tree,
    WrappedResult,
)


@pytest.mark.asyncio
async def test_nested_generic_response_alias_preserves_arguments() -> None:
    @rest.query
    async def exposed_values() -> NestedResult[int]:
        return [3]

    @rest.query
    async def exposed_reversed_values(
        invalid: bool = False,
    ) -> ReversedResult[int, str]:
        return cast(
            ReversedResult[int, str],
            {"key": ["bad"] if invalid else [3]},
        )

    class Public(Facade):
        values: Callable[..., Awaitable[NestedResult[int]]] = exposed_values
        reversed_values: Callable[..., Awaitable[ReversedResult[int, str]]] = (
            exposed_reversed_values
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
        values = await client.get("/api/public/v0/values")
        reversed_values = await client.get("/api/public/v0/reversed-values")
        invalid = await client.get(
            "/api/public/v0/reversed-values", params={"invalid": "true"}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    assert values.json() == [3]
    assert reversed_values.json() == {"key": [3]}
    assert invalid.status_code == 500
    content = schema["paths"]["/reversed-values"]["get"]["responses"]["200"][
        "content"
    ]
    reference = content["application/json"]["schema"]["$ref"].split("/")[-1]
    item = schema["components"]["schemas"][reference]["additionalProperties"]
    assert item["items"] == {"type": "integer"}


@pytest.mark.asyncio
async def test_response_or_data_type_alias_is_supported() -> None:
    @rest.query
    async def exposed_value(text: bool = False) -> DataOrResponse:
        if text:
            return PlainTextResponse("ready")
        return {"value": 3}

    class Public(Facade):
        value: Callable[..., Awaitable[DataOrResponse]] = exposed_value

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        data = await client.get("/api/public/v0/value")
        text = await client.get("/api/public/v0/value", params={"text": "true"})
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    assert data.json() == {"value": 3}
    assert text.text == "ready"
    content = schema["paths"]["/value"]["get"]["responses"]["200"]["content"]
    assert content["application/json"]["schema"]["additionalProperties"] == {
        "type": "integer"
    }


@pytest.mark.asyncio
async def test_response_or_data_generic_alias_keeps_its_type_argument() -> None:
    @rest.query
    async def exposed_values(empty: bool = False) -> GenericResult[int]:
        return None if empty else [3]

    class Public(Facade):
        values: Callable[..., Awaitable[GenericResult[int]]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        data = await client.get("/api/public/v0/values")
        empty = await client.get(
            "/api/public/v0/values", params={"empty": "true"}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    assert data.json() == [3]
    assert empty.json() is None
    result = schema["paths"]["/values"]["get"]["responses"]["200"]["content"]
    reference = result["application/json"]["schema"]["$ref"].split("/")[-1]
    choices = schema["components"]["schemas"][reference]["anyOf"]
    assert {choice["type"] for choice in choices} == {"array", "null"}
    assert next(choice for choice in choices if choice["type"] == "array")[
        "items"
    ] == {"type": "integer"}


@pytest.mark.asyncio
async def test_response_alias_can_reference_specialized_alias() -> None:
    @rest.query
    async def exposed_values() -> WrappedResult:
        return [3]

    class Public(Facade):
        values: Callable[..., Awaitable[WrappedResult]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/values")
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    assert response.json() == [3]
    content = schema["paths"]["/values"]["get"]["responses"]["200"]["content"]
    reference = content["application/json"]["schema"]["$ref"].split("/")[-1]
    choices = schema["components"]["schemas"][reference]["anyOf"]
    assert next(choice for choice in choices if choice["type"] == "array")[
        "items"
    ] == {"type": "integer"}


@pytest.mark.asyncio
async def test_response_or_recursive_data_alias() -> None:
    @rest.query
    async def exposed_values() -> Response | Tree:
        return [1, [2]]

    class Public(Facade):
        values: Callable[..., Awaitable[Response | Tree]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/values")
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    assert response.json() == [1, [2]]
    assert "Tree" in schema["components"]["schemas"]


@pytest.mark.asyncio
async def test_response_alias_preserves_inner_annotation_metadata() -> None:
    @rest.query
    async def exposed_value() -> DescribedResult:
        return {"value": 3}

    class Public(Facade):
        value: Callable[..., Awaitable[DescribedResult]] = exposed_value

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/value")
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    assert response.json() == {"value": 3}
    content = schema["paths"]["/value"]["get"]["responses"]["200"]["content"]
    assert content["application/json"]["schema"]["description"] == "Result"


@pytest.mark.asyncio
async def test_response_or_data_uses_data_annotation_for_openapi() -> None:
    @rest.query
    async def exposed_value(text: bool = False) -> Response | dict[str, int]:
        if text:
            return PlainTextResponse("ready")
        return {"value": 3}

    class Public(Facade):
        value: Callable[..., Awaitable[Response | dict[str, int]]] = (
            exposed_value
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
        data = await client.get("/api/public/v0/value")
        text = await client.get("/api/public/v0/value", params={"text": "true"})
        schema = (await client.get("/api/public/v0/openapi.json")).json()
    assert data.json() == {"value": 3}
    assert text.text == "ready"
    content = schema["paths"]["/value"]["get"]["responses"]["200"]["content"]
    assert content["application/json"]["schema"]["additionalProperties"] == {
        "type": "integer"
    }
