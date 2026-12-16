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
async def test_conditional_statuses_appear_in_openapi_without_calling_action() -> (
    None
):
    calls: list[int] = []

    @rest.query
    async def exposed_item(item_id: int) -> None:
        calls.append(item_id)
        raise HTTPException(
            status.HTTP_404_NOT_FOUND
            if item_id == 1
            else status.HTTP_409_CONFLICT
        )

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
        first = await client.get("/api/public/v0/item/1")
        second = await client.get("/api/public/v0/item/2")
    responses = schema["paths"]["/item/{item_id}"]["get"]["responses"]
    assert {"404", "409"} <= responses.keys()
    assert [first.status_code, second.status_code] == [404, 409]


def test_known_conditional_excludes_unreachable_status() -> None:
    def action() -> None:
        raise HTTPException(404 if True else 409)

    assert declared_http_errors(action) == {404}


def test_literal_conditional_excludes_unreachable_status() -> None:
    def action() -> None:
        raise HTTPException(404 if "" else 409)

    assert declared_http_errors(action) == {409}


def test_nested_conditional_is_conservative_without_executing_condition() -> (
    None
):
    calls: list[str] = []

    def condition() -> bool:
        calls.append("called")
        return True

    def action() -> None:
        raise HTTPException(
            400 if condition() else (404 if condition() else 409)
        )

    assert declared_http_errors(action) == {400, 404, 409}
    assert calls == []


def test_caught_conditional_statuses_are_not_documented() -> None:
    def action(flag: bool) -> None:
        try:
            raise HTTPException(404 if flag else 409)
        except HTTPException:
            pass

    assert declared_http_errors(action) == set()


def test_known_branch_is_documented_when_other_branch_is_dynamic() -> None:
    def action(code: int) -> None:
        raise HTTPException(404 if code == 0 else code)

    assert declared_http_errors(action) == {404}


def test_conditional_raise_documents_possible_exceptions() -> None:
    def action(flag: bool) -> None:
        raise HTTPException(404) if flag else HTTPException(409)

    assert declared_http_errors(action) == {404, 409}


def test_constant_conditional_raise_excludes_unreachable_exception() -> None:
    def action() -> None:
        raise HTTPException(404) if True else HTTPException(409)

    assert declared_http_errors(action) == {404}


@pytest.mark.asyncio
async def test_conditional_raise_matches_http_and_openapi() -> None:
    @rest.query
    async def exposed_item(item_id: int) -> None:
        raise HTTPException(404) if item_id == 1 else HTTPException(409)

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
        first = await client.get("/api/public/v0/item/1")
        second = await client.get("/api/public/v0/item/2")
    assert {"404", "409"} <= schema["paths"]["/item/{item_id}"]["get"][
        "responses"
    ].keys()
    assert [first.status_code, second.status_code] == [404, 409]
