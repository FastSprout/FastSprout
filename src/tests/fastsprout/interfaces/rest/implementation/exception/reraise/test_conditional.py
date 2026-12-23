from collections.abc import Awaitable, Callable

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.exception import (
    declared_http_errors,
)
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
async def test_openapi_omits_http_error_after_unconditional_return() -> None:
    @rest.query
    async def exposed_item() -> str:
        return "available"
        raise HTTPException(404)

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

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
        response = await client.get("/api/public/v0/item")

    assert response.json() == "available"
    assert "404" not in schema["paths"]["/item"]["get"]["responses"]


def test_unreachable_http_error_in_try_is_not_reported() -> None:
    async def handled() -> str:
        try:
            return "available"
            raise HTTPException(404)
        finally:
            pass

    assert declared_http_errors(handled) == set()


def test_unreachable_error_in_branch_and_loop_is_not_reported() -> None:
    async def handled(value: bool) -> None:
        if value:
            return
            raise HTTPException(404)
        for _ in range(1):
            break
            raise HTTPException(403)
        raise HTTPException(401)

    assert declared_http_errors(handled) == {401}


@pytest.mark.asyncio
async def test_openapi_documents_explicitly_reraised_http_error() -> None:
    calls: list[str] = []

    @rest.query
    async def exposed_item() -> str:
        try:
            raise HTTPException(404)
        except HTTPException:
            calls.append("handled")
            raise
        except Exception:
            return "handled"

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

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
    assert calls == ["handled"]
    assert "404" in schema["paths"]["/item"]["get"]["responses"]


def test_unreachable_reraise_does_not_restore_handled_error() -> None:
    async def handled() -> str:
        try:
            raise HTTPException(404)
        except HTTPException:
            return "handled"
            raise

    assert declared_http_errors(handled) == set()


@pytest.mark.asyncio
async def test_conditional_reraise_is_documented() -> None:
    @rest.query
    async def exposed_item(fail: bool = False) -> str:
        try:
            raise HTTPException(404)
        except HTTPException:
            if fail:
                raise
            return "handled"

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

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
        response = await client.get(
            "/api/public/v0/item", params={"fail": "true"}
        )
    assert response.status_code == 404
    assert "404" in schema["paths"]["/item"]["get"]["responses"]


def test_conditional_reraise_ignores_unreachable_branch() -> None:
    def unreachable() -> None:
        try:
            raise HTTPException(404)
        except HTTPException:
            if False:
                raise

    assert declared_http_errors(unreachable) == set()


def test_conditional_reraise_ignores_changed_error() -> None:
    def changed(flag: bool) -> None:
        try:
            raise HTTPException(404)
        except HTTPException as error:
            if flag:
                error.status_code = 403
                raise

    assert declared_http_errors(changed) == set()


def test_conditional_named_reraise_is_documented() -> None:
    def named(flag: bool) -> None:
        try:
            raise HTTPException(404)
        except HTTPException as error:
            if flag:
                raise error

    assert declared_http_errors(named) == {404}


def test_new_exception_before_reraise_replaces_http_error() -> None:
    async def replaced() -> None:
        try:
            raise HTTPException(404)
        except HTTPException:
            raise ValueError("replacement") from None
            raise

    assert declared_http_errors(replaced) == set()
