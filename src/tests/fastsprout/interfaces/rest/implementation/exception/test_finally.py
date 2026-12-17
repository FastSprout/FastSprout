from collections.abc import Awaitable, Callable

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.interfaces.rest.implementation.exception import (
    declared_http_errors,
)
from fastsprout.interfaces.rest.implementation.handler_docs import (
    handler_errors,
)
from fastsprout.modular import Facade, Module

from . import finally_cases


@pytest.mark.asyncio
async def test_finally_response_replaces_http_error_in_runtime_and_openapi() -> (
    None
):
    calls: list[str] = []

    exposed_item = rest.query(finally_cases(calls=calls)["exposed_item"])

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

    assert response.status_code == 200
    assert response.json() == "available"
    assert calls == ["cleanup"]
    assert "404" not in schema["paths"]["/item"]["get"]["responses"]


def test_finally_error_replaces_original_status() -> None:
    calls: list[str] = []

    async def replaced() -> None:
        try:
            raise HTTPException(404)
        finally:
            calls.append("cleanup")
            raise HTTPException(403)

    assert declared_http_errors(replaced) == {403}
    assert calls == []


@pytest.mark.parametrize(
    ("case", "statuses"),
    [
        ("break_after_error", set()),
        ("continue_after_error", set()),
        ("conditional_error", {403}),
        ("replace_on_all_branches", {403}),
        ("reraise_on_one_branch", {404}),
        ("conditional_reraise", {410}),
    ],
)
def test_finally_control_flow(case: str, statuses: set[int]) -> None:
    # given
    action = finally_cases()[case]

    # when
    result = declared_http_errors(action)

    # then
    assert result == statuses


def test_finally_reraise_keeps_original_status() -> None:
    async def reraised() -> None:
        try:
            raise HTTPException(404)
        finally:
            raise

    assert declared_http_errors(reraised) == {404}


def test_unreachable_error_after_try_finally_is_omitted() -> None:
    # given
    async def returned() -> None:
        try:
            return
        finally:
            pass
        raise HTTPException(404)

    async def conditional(fail: bool) -> None:
        try:
            if fail:
                return
        finally:
            pass
        raise HTTPException(409)

    # when
    result = declared_http_errors(returned), declared_http_errors(conditional)

    # then
    assert result == (set(), {409})


def test_try_else_requires_normal_completion() -> None:
    # given
    async def action(fail: bool) -> None:
        try:
            if fail:
                raise ValueError
            return
        except ValueError:
            raise HTTPException(403) from None
        else:
            raise HTTPException(404)

    # when
    statuses = declared_http_errors(action)

    # then
    assert statuses == {403}


def test_termination_in_finally_and_handled_exception() -> None:
    # given
    async def handled() -> None:
        try:
            raise ValueError
        except ValueError:
            pass
        finally:
            pass
        raise HTTPException(403)

    final_return = finally_cases()["final_return"]

    # when
    result = declared_http_errors(handled), declared_http_errors(final_return)

    # then
    assert result == ({403}, set())


def test_handler_ignores_return_after_terminating_try_finally() -> None:
    # given
    async def handler(request: Request, error: Exception) -> JSONResponse:
        try:
            return JSONResponse({}, status_code=404)
        finally:
            pass
        return JSONResponse({}, status_code=409)

    async def action() -> None:
        raise HTTPException(403)

    app = FastAPI()
    app.add_exception_handler(HTTPException, handler)

    # when
    statuses = handler_errors(action, app)

    # then
    assert statuses == {404}
