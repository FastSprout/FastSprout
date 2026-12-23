"""Late Core overrides inside native security providers."""

from typing import Annotated

import pytest
from fastapi import Depends as NativeDepends
from fastapi import FastAPI
from fastapi.security import OAuth2PasswordBearer, SecurityScopes

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, DependencyInjector, Depends
from fastsprout.interfaces.rest import Rest, Security, WebSocket, rest
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestClient, TestRest


class CatalogSettings(BaseSettings):
    label: str = "module"


class ValueSchema(BaseSchema):
    value: str


oauth = OAuth2PasswordBearer(
    tokenUrl="/token", scopes={"read": "Read", "outer": "Outer"}
)
injectors: list[DependencyInjector] = []


def original() -> str:
    return "original"


async def replacement(
    scopes: SecurityScopes,
    token: Annotated[str, Security(oauth, scopes=["read"])],
    settings: CatalogSettings = Depends(),
) -> str:
    return f"{settings.label}/{'/'.join(scopes.scopes)}/{token}"


async def native_replacement(
    scopes: SecurityScopes,
    token: Annotated[str, Security(oauth, scopes=["read"])],
) -> str:
    return f"{CatalogSettings().label}/{'/'.join(scopes.scopes)}/{token}"


async def guard(
    scopes: SecurityScopes, value: Annotated[str, Depends(original)]
) -> ValueSchema:
    return ValueSchema(value=f"{'/'.join(scopes.scopes)}|{value}")


@rest.get("/profile")
async def profile(
    value: Annotated[ValueSchema, Security(guard, scopes=["outer"])],
) -> ValueSchema:
    return value


async def socket_user(websocket: WebSocket) -> str:
    return websocket.headers["X-User"]


async def socket_replacement(
    user: Annotated[str, Security(socket_user)],
    settings: CatalogSettings = Depends(),
) -> str:
    return f"{settings.label}/{user}"


async def socket_guard(value: Annotated[str, Depends(original)]) -> str:
    return value


@rest.websocket("/chat")
async def chat(
    websocket: WebSocket, value: Annotated[str, Security(socket_guard)]
) -> None:
    await websocket.accept()
    await websocket.send_text(value)
    await websocket.close()


class CatalogFacade(Facade): ...


def configure(injector: DependencyInjector) -> None:
    injectors.append(injector)


def configure_registered(injector: DependencyInjector) -> None:
    configure(injector)
    injector.dependency_providers[original] = lambda: "registered"


async def native_guard(
    scopes: SecurityScopes, value: Annotated[str, NativeDepends(original)]
) -> ValueSchema:
    return ValueSchema(value=f"{'/'.join(scopes.scopes)}|{value}")


native = FastAPI()


@native.get("/profile")
async def native_profile(
    value: Annotated[ValueSchema, Security(native_guard, scopes=["outer"])],
) -> ValueSchema:
    return value


@pytest.mark.asyncio
async def test_late_core_security_matches_fastapi_scopes() -> None:
    api = Rest()
    api.include(Module(CatalogFacade, CatalogSettings(), configure=configure))
    async with (
        TestRest(api.asgi(Boot(api))) as client,
        TestRest(native) as control,
    ):
        injectors[-1].dependency_overrides[original] = replacement
        native.dependency_overrides[original] = native_replacement
        denied = await client.get("/api/catalog/v0/profile")
        actual = await client.get(
            "/api/catalog/v0/profile", headers={"Authorization": "Bearer token"}
        )
        expected = await control.get(
            "/profile", headers={"Authorization": "Bearer token"}
        )
    native.dependency_overrides.clear()
    assert denied.status_code == 401
    assert actual.status_code == expected.status_code == 200
    assert (
        actual.json()
        == expected.json()
        == {"value": "outer|module/outer/token"}
    )


@pytest.mark.asyncio
async def test_registered_core_override_and_native_priority() -> None:
    api = Rest()
    api.include(
        Module(CatalogFacade, CatalogSettings(), configure=configure_registered)
    )
    app = api.asgi(Boot(api))
    path = "/api/catalog/v0/profile"
    async with TestRest(app) as client:
        initial = await client.get(path)
        injectors[-1].dependency_overrides[original] = lambda: "core"
        core = await client.get(path)
        injectors[-1].dependency_overrides[original] = replacement
        secure = await client.get(
            path, headers={"Authorization": "Bearer token"}
        )
        app.dependency_overrides[original] = lambda: "native"
        native_response = await client.get(path)
        del app.dependency_overrides[original]
        restored = await client.get(
            path, headers={"Authorization": "Bearer token"}
        )
    assert initial.json() == {"value": "outer|registered"}
    assert core.json() == {"value": "outer|core"}
    assert (
        secure.json()
        == restored.json()
        == {"value": "outer|module/outer/token"}
    )
    assert native_response.json() == {"value": "outer|native"}


def test_late_core_security_inside_websocket() -> None:
    api = Rest()
    api.include(Module(CatalogFacade, CatalogSettings(), configure=configure))
    with TestClient(api.asgi(Boot(api))) as client:
        with client.websocket_connect("/api/catalog/v0/chat") as websocket:
            assert websocket.receive_text() == "original"
        injectors[-1].dependency_overrides[original] = socket_replacement
        with client.websocket_connect(
            "/api/catalog/v0/chat", headers={"X-User": "Ada"}
        ) as websocket:
            assert websocket.receive_text() == "module/Ada"


async def initially_secured(
    token: Annotated[str, Security(oauth, scopes=["read"])],
    value: Annotated[str, Depends(original)],
) -> str:
    return f"initial/{value}/{token}"


async def initial_guard(
    value: Annotated[str, Depends(initially_secured)],
) -> ValueSchema:
    return ValueSchema(value=value)


@rest.get("/initial")
async def initially_protected(
    value: Annotated[ValueSchema, Security(initial_guard)],
) -> ValueSchema:
    return value


@pytest.mark.asyncio
async def test_late_override_replaces_existing_nested_security() -> None:
    api = Rest()
    api.include(Module(CatalogFacade, CatalogSettings(), configure=configure))
    async with TestRest(api.asgi(Boot(api))) as client:
        initial = await client.get(
            "/api/catalog/v0/initial", headers={"Authorization": "Bearer token"}
        )
        injectors[-1].dependency_overrides[original] = lambda: "inner"
        nested = await client.get(
            "/api/catalog/v0/initial", headers={"Authorization": "Bearer token"}
        )
        injectors[-1].dependency_overrides[original] = replacement
        secured_nested = await client.get(
            "/api/catalog/v0/initial", headers={"Authorization": "Bearer token"}
        )
        injectors[-1].dependency_overrides[initially_secured] = lambda: "core"
        replaced = await client.get("/api/catalog/v0/initial")
    assert initial.json() == {"value": "initial/original/token"}
    assert nested.json() == {"value": "initial/inner/token"}
    assert secured_nested.status_code == 200
    assert "initial/module/" in secured_nested.json()["value"]
    assert replaced.json() == {"value": "core"}


def configure_startup_security(injector: DependencyInjector) -> None:
    configure(injector)
    injector.dependency_overrides[original] = replacement


@pytest.mark.asyncio
async def test_nested_core_security_configured_at_startup_is_documented() -> (
    None
):
    api = Rest()
    api.include(
        Module(
            CatalogFacade,
            CatalogSettings(),
            configure=configure_startup_security,
        )
    )
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/catalog/v0/profile", headers={"Authorization": "Bearer token"}
        )
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()
    assert response.json() == {"value": "outer|module/outer/token"}
    assert schema["paths"]["/profile"]["get"]["security"] == [
        {"OAuth2PasswordBearer": ["outer", "read"]}
    ]
