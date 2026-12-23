from collections.abc import Awaitable, Callable
from typing import TypeAliasType, cast, get_origin

import pytest
from fastapi.responses import PlainTextResponse, Response
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core.types.aliases import resolve_alias
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

type NativeResponse = Response
type NativeResponseChain = NativeResponse
type Identity[T] = T
type GenericResult[T] = T | dict[str, int]
type NestedResult[T] = GenericResult[T]


def test_alias_cycles_terminate() -> None:
    # given
    namespace: dict[str, object] = {}
    exec(
        "type CycleA = CycleB\ntype CycleB = CycleA\ntype GenericCycle[T] = GenericCycle[T]",
        namespace,
    )
    plain_alias = cast(TypeAliasType, namespace["CycleA"])
    generic_alias = cast(TypeAliasType, namespace["GenericCycle"])

    # when
    plain = resolve_alias(plain_alias)[0]
    generic = resolve_alias(generic_alias[int])[0]

    # then
    assert plain is plain_alias
    assert get_origin(generic) is generic_alias


@pytest.mark.asyncio
async def test_response_member_alias_preserves_data_validation() -> None:
    # given
    @rest.query
    async def exposed_value(
        text: bool = False, invalid: bool = False
    ) -> NativeResponseChain | dict[str, int]:
        if text:
            return PlainTextResponse("ready")
        return cast(dict[str, int], {"value": "bad" if invalid else 3})

    class Public(Facade):
        value: Callable[
            ..., Awaitable[NativeResponseChain | dict[str, int]]
        ] = exposed_value

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        data = await client.get("/api/public/v0/value")
        native = await client.get(
            "/api/public/v0/value", params={"text": "true"}
        )
        invalid = await client.get(
            "/api/public/v0/value", params={"invalid": "true"}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert data.json() == {"value": 3}
    assert native.text == "ready"
    assert invalid.status_code == 500
    content = schema["paths"]["/value"]["get"]["responses"]["200"]["content"]
    assert content["application/json"]["schema"]["additionalProperties"] == {
        "type": "integer"
    }


@pytest.mark.asyncio
async def test_response_in_generic_alias_preserves_data_validation() -> None:
    # given
    @rest.query
    async def exposed_member(
        text: bool = False,
    ) -> Identity[Response] | dict[str, int]:
        return PlainTextResponse("ready") if text else {"value": 3}

    @rest.query
    async def exposed_nested(
        text: bool = False, invalid: bool = False
    ) -> NestedResult[Response]:
        if text:
            return PlainTextResponse("ready")
        return cast(dict[str, int], {"value": "bad" if invalid else 3})

    class Public(Facade):
        member: Callable[
            ..., Awaitable[Identity[Response] | dict[str, int]]
        ] = exposed_member

        nested: Callable[..., Awaitable[NestedResult[Response]]] = (
            exposed_nested
        )

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        member = await client.get("/api/public/v0/member")
        data = await client.get("/api/public/v0/nested")
        native = await client.get(
            "/api/public/v0/nested", params={"text": "true"}
        )
        invalid = await client.get(
            "/api/public/v0/nested", params={"invalid": "true"}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert member.json() == data.json() == {"value": 3}
    assert native.text == "ready"
    assert invalid.status_code == 500
    content = schema["paths"]["/nested"]["get"]["responses"]["200"]["content"]
    reference = content["application/json"]["schema"]["$ref"].split("/")[-1]
    assert schema["components"]["schemas"][reference][
        "additionalProperties"
    ] == {"type": "integer"}


@pytest.mark.asyncio
async def test_union_wrapped_in_identity_alias_preserves_validation() -> None:
    # given
    @rest.query
    async def exposed_wrapped(
        text: bool = False, invalid: bool = False
    ) -> Identity[Response | dict[str, int]]:
        if text:
            return PlainTextResponse("ready")
        return cast(dict[str, int], {"value": "bad" if invalid else 3})

    @rest.query
    async def exposed_repeated(
        invalid: bool = False,
    ) -> Identity[Identity[Response | dict[str, int]]]:
        return cast(dict[str, int], {"value": "bad" if invalid else 4})

    class Public(Facade):
        wrapped: Callable[
            ..., Awaitable[Identity[Response | dict[str, int]]]
        ] = exposed_wrapped

        repeated: Callable[
            ..., Awaitable[Identity[Identity[Response | dict[str, int]]]]
        ] = exposed_repeated

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        wrapped = await client.get("/api/public/v0/wrapped")
        native = await client.get(
            "/api/public/v0/wrapped", params={"text": "true"}
        )
        invalid = await client.get(
            "/api/public/v0/wrapped", params={"invalid": "true"}
        )
        repeated = await client.get("/api/public/v0/repeated")
        repeated_invalid = await client.get(
            "/api/public/v0/repeated", params={"invalid": "true"}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert wrapped.json() == {"value": 3}
    assert native.text == "ready"
    assert invalid.status_code == 500
    assert repeated.json() == {"value": 4}
    assert repeated_invalid.status_code == 500
    for path in ("wrapped", "repeated"):
        response_schema = schema["paths"][f"/{path}"]["get"]["responses"][
            "200"
        ]["content"]["application/json"]["schema"]
        alias_name = response_schema["$ref"].split("/")[-1]
        assert schema["components"]["schemas"][alias_name][
            "additionalProperties"
        ] == {"type": "integer"}


@pytest.mark.asyncio
async def test_resolve_alias_without_data_alternative() -> None:
    # given
    @rest.query
    async def exposed_raw() -> Identity[NativeResponseChain]:
        return PlainTextResponse("raw")

    class Public(Facade):
        raw: Callable[..., Awaitable[Identity[NativeResponseChain]]] = (
            exposed_raw
        )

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
        response = await client.get("/api/public/v0/raw")

    # then
    assert response.text == "raw"
