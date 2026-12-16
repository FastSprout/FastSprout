from collections.abc import Awaitable, Callable
from enum import IntEnum

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.exception import (
    declared_http_errors,
)
from fastsprout.modular import Facade, Module

MISSING = HTTPException(404, "Missing")


@pytest.mark.asyncio
async def test_openapi_documents_existing_exception_without_running_action() -> (
    None
):
    calls: list[str] = []

    @rest.query
    async def exposed_item() -> None:
        calls.append("called")
        raise MISSING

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
    assert "404" in schema["paths"]["/item"]["get"]["responses"]
    assert response.status_code == 404


def test_caught_existing_exception_is_not_documented() -> None:
    def action() -> None:
        try:
            raise MISSING
        except HTTPException:
            pass

    assert declared_http_errors(action) == set()


def test_captured_exception_and_custom_properties_are_not_executed() -> None:
    calls: list[str] = []
    captured = HTTPException(409)

    class CustomError(HTTPException):
        @property
        def status_code(self) -> int:
            calls.append("executed")
            return 418

    custom = CustomError.__new__(CustomError)

    def action() -> None:
        if calls:
            raise captured
        raise custom

    assert declared_http_errors(action) == {409}
    assert calls == []


def test_enum_status_on_existing_exception_avoids_custom_conversion() -> None:
    calls: list[str] = []

    class Status(IntEnum):
        MISSING = 404

        def __int__(self) -> int:
            calls.append("conversion")
            return 500

    captured = HTTPException(Status.MISSING)

    def action() -> None:
        raise captured

    assert declared_http_errors(action) == {404}
    assert calls == []


def test_mutated_exception_status_is_not_statically_documented() -> None:
    captured = HTTPException(404)

    def action() -> None:
        captured.status_code = 409
        raise captured

    assert declared_http_errors(action) == set()
