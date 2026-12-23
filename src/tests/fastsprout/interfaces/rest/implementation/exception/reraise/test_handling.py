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
async def test_named_reraise_is_documented() -> None:
    @rest.query
    async def exposed_item() -> str:
        try:
            raise HTTPException(404)
        except HTTPException as error:
            raise error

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
    assert response.status_code == 404
    assert "404" in schema["paths"]["/item"]["get"]["responses"]


def test_named_reraise_after_other_statements_is_not_executed() -> None:
    calls: list[str] = []

    async def escaping() -> None:
        try:
            raise HTTPException(404)
        except HTTPException as error:
            calls.append("handled")
            raise error

    assert declared_http_errors(escaping) == {404}
    assert calls == []


def test_changed_status_before_bare_reraise_is_not_reported() -> None:
    async def changed() -> None:
        try:
            raise HTTPException(404)
        except HTTPException as error:
            error.status_code = 403
            raise

    assert declared_http_errors(changed) == set()


def test_reassigned_error_is_not_treated_as_named_reraise() -> None:
    async def replaced() -> None:
        try:
            raise HTTPException(404)
        except HTTPException as error:
            assert error.status_code == 404
            error = HTTPException(403)
            raise error

    assert 404 not in declared_http_errors(replaced)


def test_reassigning_error_does_not_change_bare_reraise() -> None:
    async def escaping() -> None:
        try:
            raise HTTPException(404)
        except HTTPException as error:
            assert error.status_code == 404
            error = HTTPException(403)
            raise

    assert 404 in declared_http_errors(escaping)


def test_outer_handler_still_catches_an_inner_reraise() -> None:
    async def handled() -> str:
        try:
            try:
                raise HTTPException(404)
            except HTTPException:
                raise
        except HTTPException:
            return "handled"

    assert declared_http_errors(handled) == set()


def test_first_matching_reraise_precedes_a_later_broad_handler() -> None:
    async def escaping() -> None:
        try:
            raise HTTPException(404)
        except HTTPException:
            raise
        except Exception:
            pass

    assert declared_http_errors(escaping) == {404}


def test_unknown_reraise_does_not_hide_later_possible_handler() -> None:
    dynamic_handler: type[Exception] = ValueError

    async def ambiguous() -> None:
        try:
            raise HTTPException(404)
        except dynamic_handler:
            raise
        except HTTPException:
            pass

    assert declared_http_errors(ambiguous) == set()


def test_first_matching_handler_still_suppresses_error() -> None:
    async def handled() -> None:
        try:
            raise HTTPException(404)
        except HTTPException:
            pass
        except Exception:
            raise

    assert declared_http_errors(handled) == set()


def test_known_match_in_handler_tuple_precedes_later_handler() -> None:
    dynamic_handler: type[Exception] = ValueError

    async def escaping() -> None:
        try:
            raise HTTPException(404)
        except (dynamic_handler, HTTPException):
            raise
        except Exception:
            pass

    assert declared_http_errors(escaping) == {404}


def test_unknown_match_in_handler_tuple_remains_conservative() -> None:
    dynamic_handler: type[Exception] = ValueError

    async def ambiguous() -> None:
        try:
            raise HTTPException(404)
        except (dynamic_handler, ValueError):
            raise
        except HTTPException:
            pass

    assert declared_http_errors(ambiguous) == set()


def test_exception_group_reraise_is_not_a_direct_http_exception() -> None:
    async def grouped() -> None:
        try:
            raise HTTPException(404)
        except* HTTPException:
            raise

    assert declared_http_errors(grouped) == set()


def test_unrelated_exception_group_handler_keeps_http_error() -> None:
    async def escaping() -> None:
        try:
            raise HTTPException(404)
        except* ValueError:
            raise

    assert declared_http_errors(escaping) == {404}
