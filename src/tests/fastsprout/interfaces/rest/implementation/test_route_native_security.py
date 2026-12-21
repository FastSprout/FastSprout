from collections.abc import AsyncIterator
from typing import Annotated

import pytest
from fastapi.security import OAuth2PasswordBearer, SecurityScopes

from fastsprout.boot import Boot
from fastsprout.core import DependencyInjector, Depends
from fastsprout.interfaces.rest import Rest, Security, WebSocket, rest
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestClient, TestRest


class SecuritySettings(BaseSettings):
    label: str = "default"


@pytest.mark.asyncio
async def test_route_security_uses_module_settings_and_preserves_scopes() -> (
    None
):
    # given
    events: list[str] = []
    injectors: list[DependencyInjector] = []
    oauth = OAuth2PasswordBearer(tokenUrl="/token", scopes={"read": "Read"})

    async def authorize(
        scopes: SecurityScopes,
        token: Annotated[str, Security(oauth)],
        settings: SecuritySettings = Depends(),
    ) -> AsyncIterator[None]:
        events.append(
            f"open:{settings.label}:{token}:{','.join(scopes.scopes)}"
        )
        try:
            yield
        finally:
            events.append(f"close:{settings.label}")

    async def replacement(settings: SecuritySettings = Depends()) -> None:
        events.append(f"replacement:{settings.label}")

    @rest(dependencies=[Security(authorize, scopes=["read"])])
    class PricesService:
        @rest.get("/price", dependencies=[])
        async def price(self) -> int:
            return 12

    @rest.get("/direct", dependencies=[Security(oauth, scopes=["read"])])
    async def direct() -> int:
        return 12

    class Catalog(Facade):
        prices: PricesService
        direct_price = direct

    api = Rest()
    api.include(
        Module(
            Catalog,
            SecuritySettings(label="module"),
            configure=injectors.append,
        )
    )
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        path = "/api/catalog/v0/price"
        headers = {"Authorization": "Bearer token"}
        denied = await client.get(path)
        allowed = await client.get(path, headers=headers)
        injectors[0].dependency_overrides[SecuritySettings] = lambda: (
            SecuritySettings(label="core")
        )
        configured = await client.get(path, headers=headers)
        direct_response = await client.get(
            "/api/catalog/v0/direct", headers=headers
        )
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()
        app.dependency_overrides[authorize] = replacement
        replaced = await client.get(path)

    # then
    assert denied.status_code == 401
    assert allowed.status_code == configured.status_code == 200
    assert direct_response.status_code == replaced.status_code == 200
    assert events == [
        "open:module:token:read",
        "close:module",
        "open:core:token:read",
        "close:core",
        "replacement:core",
    ]
    expected = [{"OAuth2PasswordBearer": ["read"]}]
    assert schema["paths"]["/price"]["get"]["security"] == expected
    assert schema["paths"]["/direct"]["get"]["security"] == expected


@pytest.mark.asyncio
async def test_route_security_scheme_override_uses_module_settings() -> None:
    # given
    events: list[str] = []
    oauth = OAuth2PasswordBearer(tokenUrl="/token")

    async def replacement(settings: SecuritySettings = Depends()) -> str:
        events.append(settings.label)
        return "token"

    @rest.get("/price", dependencies=[Security(oauth)])
    async def price() -> int:
        return 12

    class Catalog(Facade):
        value = price

    api = Rest()
    api.include(Module(Catalog, SecuritySettings(label="module")))
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        app.dependency_overrides[oauth] = replacement
        response = await client.get("/api/catalog/v0/price")

    # then
    assert response.status_code == 200
    assert events == ["module"]


@pytest.mark.asyncio
async def test_late_native_security_override_uses_module_settings() -> None:
    # given
    events: list[str] = []

    async def authorize() -> None:
        events.append("original")

    async def replacement(settings: SecuritySettings = Depends()) -> None:
        events.append(settings.label)

    @rest.get("/price", dependencies=[Security(authorize)])
    async def price() -> int:
        return 12

    class Catalog(Facade):
        value = price

    api = Rest()
    api.include(Module(Catalog, SecuritySettings(label="module")))
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        original = await client.get("/api/catalog/v0/price")
        app.dependency_overrides[authorize] = replacement
        replaced = await client.get("/api/catalog/v0/price")

    # then
    assert original.status_code == replaced.status_code == 200
    assert events == ["original", "module"]


def test_websocket_route_security_uses_module_settings() -> None:
    # given
    events: list[str] = []

    async def authorize(settings: SecuritySettings = Depends()) -> None:
        events.append(settings.label)

    @rest.websocket("/chat", dependencies=[Security(authorize)])
    async def chat(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.close()

    class Catalog(Facade):
        socket = chat

    api = Rest()
    api.include(Module(Catalog, SecuritySettings(label="module")))

    # when
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect("/api/catalog/v0/chat"):
            pass

    # then
    assert events == ["module"]
