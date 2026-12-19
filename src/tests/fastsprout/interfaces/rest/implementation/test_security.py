from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, Header, HTTPException, Security
from fastapi.security import (
    APIKeyCookie,
    APIKeyHeader,
    APIKeyQuery,
    HTTPAuthorizationCredentials,
    HTTPBearer,
    OAuth2PasswordBearer,
    SecurityScopes,
)
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


@pytest.mark.asyncio
async def test_fastapi_oauth2_scopes_are_enforced_and_documented() -> None:
    oauth = OAuth2PasswordBearer(
        tokenUrl="token", scopes={"read:items": "Read items"}
    )

    async def authorize(
        scopes: SecurityScopes, token: Annotated[str, Depends(oauth)]
    ) -> str:
        if token != "reader" or scopes.scopes != ["read:items"]:
            raise HTTPException(status_code=403)
        return token

    @rest.query
    async def exposed_items(
        user: Annotated[str, Security(authorize, scopes=["read:items"])],
    ) -> str:
        return user

    class Public(Facade):
        items: Callable[..., Awaitable[str]] = exposed_items

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        denied = await client.get(
            "/api/public/v0/items", headers={"Authorization": "Bearer other"}
        )
        allowed = await client.get(
            "/api/public/v0/items", headers={"Authorization": "Bearer reader"}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert denied.status_code == 403
    assert allowed.json() == "reader"
    assert schema["paths"]["/items"]["get"]["security"] == [
        {"OAuth2PasswordBearer": ["read:items"]}
    ]


@pytest.mark.asyncio
async def test_fastapi_security_is_exposed_and_documented() -> None:
    # given
    bearer = HTTPBearer()

    @rest.query
    async def exposed_token(
        credentials: Annotated[HTTPAuthorizationCredentials, Security(bearer)],
    ) -> str:
        return credentials.credentials

    class Public(Facade):
        token: Callable[..., Awaitable[str]] = exposed_token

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
        denied = await client.get("/api/public/v0/token")
        allowed = await client.get(
            "/api/public/v0/token", headers={"Authorization": "Bearer secret"}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert denied.status_code == 401
    assert allowed.json() == "secret"
    assert schema["paths"]["/token"]["get"]["security"] == [{"HTTPBearer": []}]


@pytest.mark.asyncio
async def test_fastapi_dependency_receives_request_input_and_override() -> None:
    # given
    async def principal(x_user: Annotated[str, Header()]) -> str:
        return x_user

    async def replacement() -> str:
        return "override"

    @rest.query
    async def exposed_user(name: Annotated[str, Depends(principal)]) -> str:
        return name

    @rest.query
    async def exposed_item(
        name: Annotated[str, Depends(principal)], item_id: int
    ) -> str:
        return f"{name}:{item_id}"

    class Public(Facade):
        user: Callable[..., Awaitable[str]] = exposed_user

        item: Callable[..., Awaitable[str]] = exposed_item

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
        missing = await client.get("/api/public/v0/user")
        original = await client.get(
            "/api/public/v0/user", headers={"x-user": "alice"}
        )
        item = await client.get(
            "/api/public/v0/item/3", headers={"x-user": "alice"}
        )
        app.dependency_overrides = {principal: replacement}
        overridden = await client.get("/api/public/v0/user")

    # then
    assert missing.status_code == 422
    assert original.json() == "alice"
    assert item.json() == "alice:3"
    assert overridden.json() == "override"


@pytest.mark.asyncio
async def test_app_dependencies_apply_to_versioned_actions() -> None:
    # given
    bearer = HTTPBearer()

    @rest.query
    async def exposed_health() -> bool:
        return True

    class Public(Facade):
        health: Callable[..., Awaitable[bool]] = exposed_health

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.router.dependencies.append(Depends(bearer))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        denied = await client.get("/api/public/v0/health")
        allowed = await client.get(
            "/api/public/v0/health", headers={"Authorization": "Bearer secret"}
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    # then
    assert denied.status_code == 401
    assert allowed.json() is True
    assert schema["paths"]["/health"]["get"]["security"] == [{"HTTPBearer": []}]


class TestAPIKeySecurity:
    @pytest.mark.parametrize("location", ["header", "cookie", "query"])
    @pytest.mark.parametrize("auto_error", [True, False])
    @pytest.mark.asyncio
    async def test_native_key_security(
        self, location: str, auto_error: bool
    ) -> None:
        # given
        schemes = {
            "header": APIKeyHeader,
            "cookie": APIKeyCookie,
            "query": APIKeyQuery,
        }
        scheme = schemes[location](name="access-key", auto_error=auto_error)

        async def token(
            value: Annotated[str | None, Security(scheme)],
        ) -> str | None:
            return value

        native = FastAPI()
        native.get("/token")(token)
        exposed = rest.query(token)

        class Public(Facade):
            token: Callable[..., Awaitable[str | None]] = exposed

        api = Rest()
        api.include(Module(Public))
        app = api.asgi(Boot(api))
        headers = {
            "header": {"access-key": "secret"},
            "cookie": {"cookie": "access-key=secret"},
            "query": {},
        }[location]
        params = {"access-key": "secret"} if location == "query" else {}

        # when
        async with TestRest(native) as reference, TestRest(app) as client:
            expected = [
                await reference.get("/token"),
                await reference.get("/token", headers=headers, params=params),
            ]
            actual = [
                await client.get("/api/public/v0/token"),
                await client.get(
                    "/api/public/v0/token", headers=headers, params=params
                ),
            ]
            expected_schema = (await reference.get("/openapi.json")).json()
            actual_schema = (
                await client.get("/api/public/v0/openapi.json")
            ).json()

        # then
        assert [
            (response.status_code, response.json()) for response in actual
        ] == [(response.status_code, response.json()) for response in expected]
        assert actual[1].status_code == 200
        assert actual[1].json() == "secret"
        assert (
            actual_schema["components"]["securitySchemes"]
            == expected_schema["components"]["securitySchemes"]
        )
        assert (
            actual_schema["paths"]["/token"]["get"]["security"]
            == expected_schema["paths"]["/token"]["get"]["security"]
        )
