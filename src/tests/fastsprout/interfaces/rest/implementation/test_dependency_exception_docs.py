from collections.abc import Awaitable, Callable
from functools import partial, wraps
from typing import Annotated

import pytest
from fastapi import Depends, Header, HTTPException
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


def authorization_dependency(calls: list[str]):
    async def authenticate(token: Annotated[str, Header()]) -> str:
        calls.append("authenticate")
        if token != "valid":
            raise HTTPException(401)
        return token

    async def authorize(token: Annotated[str, Depends(authenticate)]) -> None:
        calls.append("authorize")
        if token == "valid":
            raise HTTPException(403)

    return authorize


@pytest.mark.asyncio
async def test_openapi_documents_errors_from_nested_fastapi_dependencies() -> (
    None
):
    calls: list[str] = []

    authorize = authorization_dependency(calls)

    @rest.query(dependencies=[Depends(authorize)])
    async def exposed_item() -> int:
        calls.append("action")
        return 1

    class Public(Facade):
        item: Callable[..., Awaitable[int]] = exposed_item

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
        unauthorized = await client.get(
            "/api/public/v0/item", headers={"token": "bad"}
        )
        forbidden = await client.get(
            "/api/public/v0/item", headers={"token": "valid"}
        )
    responses = schema["paths"]["/item"]["get"]["responses"]
    assert {"401", "403"} <= responses.keys()
    assert [unauthorized.status_code, forbidden.status_code] == [401, 403]
    assert "action" not in calls


@pytest.mark.asyncio
async def test_callable_dependency_error_is_documented_and_configured_description_wins() -> (
    None
):
    class Permission:
        async def __call__(self) -> None:
            raise HTTPException(403)

    @rest.get("/automatic", dependencies=[Depends(Permission())])
    async def exposed_automatic() -> int:
        return 1

    @rest.query(
        dependencies=[Depends(Permission())],
        responses={"403": {"description": "Restricted"}},
    )
    async def exposed_item() -> int:
        return 1

    class Public(Facade):
        automatic: Callable[..., Awaitable[int]] = exposed_automatic

        item: Callable[..., Awaitable[int]] = exposed_item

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
        denied = await client.get("/api/public/v0/item")
    assert "403" in schema["paths"]["/automatic"]["get"]["responses"]
    assert (
        schema["paths"]["/item"]["get"]["responses"]["403"]["description"]
        == "Restricted"
    )
    assert denied.status_code == 403


@pytest.mark.asyncio
async def test_application_and_parameter_dependency_errors_are_documented() -> (
    None
):
    async def app_guard() -> None:
        raise HTTPException(401)

    async def endpoint_guard() -> str:
        raise HTTPException(403)

    @rest.query
    async def exposed_item(
        user: Annotated[str, Depends(endpoint_guard)],
    ) -> str:
        return user

    class Public(Facade):
        item: Callable[..., Awaitable[str]] = exposed_item

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.dependencies.append(Depends(app_guard))
    app.router.responses["401"] = {"description": "Sign in"}
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        schema = (await client.get("/api/public/v0/openapi.json")).json()
        denied = await client.get("/api/public/v0/item")
    responses = schema["paths"]["/item"]["get"]["responses"]
    assert responses["401"]["description"] == "Sign in"
    assert responses["403"]["description"] == "Forbidden"
    assert denied.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("wrapped", [False, True])
async def test_partial_dependency_error_is_documented(wrapped: bool) -> None:
    def guard(scope: str) -> None:
        if scope == "admin":
            raise HTTPException(403)

    provider = partial(guard, "admin")

    @wraps(provider)
    def wrapped_guard() -> None:
        provider()

    @rest.query(dependencies=[Depends(wrapped_guard if wrapped else provider)])
    async def exposed_item() -> int:
        return 1

    class Public(Facade):
        item: Callable[..., Awaitable[int]] = exposed_item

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
        denied = await client.get("/api/public/v0/item")
    assert "403" in schema["paths"]["/item"]["get"]["responses"]
    assert denied.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["static", "class"])
async def test_descriptor_callable_dependency_error_is_documented(
    method: str,
) -> None:
    class StaticPermission:
        @staticmethod
        def __call__() -> None:
            raise HTTPException(403)

    class ClassPermission:
        @classmethod
        def __call__(cls) -> None:
            raise HTTPException(403)

    permission = StaticPermission() if method == "static" else ClassPermission()

    @rest.query(dependencies=[Depends(permission)])
    async def exposed_item() -> int:
        return 1

    class Public(Facade):
        item: Callable[..., Awaitable[int]] = exposed_item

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
        denied = await client.get("/api/public/v0/item")
    assert "403" in schema["paths"]["/item"]["get"]["responses"]
    assert denied.status_code == 403
