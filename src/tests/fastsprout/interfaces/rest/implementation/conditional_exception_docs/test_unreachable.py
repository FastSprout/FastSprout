from collections.abc import Awaitable, Callable

import pytest
from fastapi import HTTPException, status
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.exception import (
    declared_http_errors,
)
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
async def test_openapi_omits_errors_in_unreachable_branches() -> None:
    calls: list[str] = []

    @rest.query
    async def exposed_item() -> None:
        calls.append("called")
        if 0:
            raise HTTPException(418)
        if 1:
            pass
        else:
            raise HTTPException(419)
        while "":
            raise HTTPException(420)
        raise HTTPException(404)

    class Public(Facade):
        item: Callable[..., Awaitable[None]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        assert calls == []
        response = await client.get("/api/public/v0/item")

    responses = schema["paths"]["/item"]["get"]["responses"]
    assert response.status_code == 404
    assert "404" in responses
    assert not {"418", "419", "420"} & responses.keys()


def test_constant_loop_preserves_else_and_dynamic_branches() -> None:
    async def action(flag: bool) -> None:
        while False:
            raise HTTPException(418)
        else:
            if flag:
                raise HTTPException(409)
            raise HTTPException(404)

    assert declared_http_errors(action) == {404, 409}


def test_terminated_conditional_does_not_document_later_raises() -> None:
    async def constant() -> None:
        if True:
            raise HTTPException(404)
        raise HTTPException(418)

    async def dynamic(flag: bool) -> None:
        if flag:
            raise HTTPException(404)
        else:
            raise HTTPException(409)
        raise HTTPException(418)

    assert declared_http_errors(constant) == {404}
    assert declared_http_errors(dynamic) == {404, 409}


@pytest.mark.asyncio
async def test_openapi_documents_unpacked_http_exception() -> None:
    calls: list[str] = []

    @rest.query
    async def exposed_item() -> None:
        calls.append("called")
        raise HTTPException(**{"status_code": status.HTTP_404_NOT_FOUND})

    class Public(Facade):
        item: Callable[..., Awaitable[None]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        assert calls == []
        response = await client.get("/api/public/v0/item")

    assert response.status_code == 404
    assert "404" in schema["paths"]["/item"]["get"]["responses"]


def test_unpacked_exception_arguments_are_resolved_without_running_code() -> (
    None
):
    calls: list[str] = []

    def detail() -> str:
        calls.append("called")
        return "detail"

    async def nested() -> None:
        raise HTTPException(
            **{"status_code": 404, **{"status_code": 403}, "detail": detail()}
        )

    async def positional() -> None:
        raise HTTPException(*(401,), **{"detail": "denied"})

    assert declared_http_errors(nested) == {403}
    assert declared_http_errors(positional) == {401}
    assert calls == []


def test_unknown_expansion_preserves_known_status_but_conflicts_do_not() -> (
    None
):
    async def duplicate() -> None:
        raise HTTPException(**{"status_code": 404}, **{"status_code": 403})

    async def dynamic(options: dict[str, object]) -> None:
        raise HTTPException(404, **options)  # type: ignore[arg-type]

    async def collision(options: dict[str, object]) -> None:
        raise HTTPException(404, **{"status_code": 403, **options})  # type: ignore[arg-type]

    async def overwritten(options: dict[str, object]) -> None:
        raise HTTPException(**{"status_code": 404, **options})  # type: ignore[arg-type]

    assert declared_http_errors(duplicate) == set()
    assert declared_http_errors(dynamic) == {404}
    assert declared_http_errors(collision) == set()
    assert declared_http_errors(overwritten) == set()


def test_unknown_positional_tail_keeps_explicit_status() -> None:
    async def action(extra: tuple[object, ...]) -> None:
        raise HTTPException(404, *extra)  # type: ignore[arg-type]

    assert declared_http_errors(action) == {404}


def test_unknown_or_invalid_exception_arguments_are_not_guessed() -> None:
    calls: list[str] = []

    async def unknown_position(arguments: tuple[object, ...]) -> None:
        calls.append("called")
        raise HTTPException(*arguments)  # type: ignore[arg-type]

    async def unknown_key(key: str) -> None:
        calls.append("called")
        raise HTTPException(**{key: 404})

    async def unknown_keyword() -> None:
        calls.append("called")
        raise HTTPException(**{"status_code": 404, "unsupported": "value"})  # type: ignore[arg-type]

    assert declared_http_errors(unknown_position) == set()
    assert declared_http_errors(unknown_key) == set()
    assert declared_http_errors(unknown_keyword) == set()
    assert calls == []
