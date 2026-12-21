"""Keep shared native dependencies cached when security is adapted."""

import asyncio
from inspect import Parameter
from typing import Annotated

import pytest
from fastapi import Depends as NativeDepends
from fastapi.security import (
    HTTPBasic,
    HTTPBasicCredentials,
    OAuth2PasswordBearer,
    SecurityScopes,
)

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Rest, Security, rest
from fastsprout.interfaces.rest.implementation.providers import (
    shared_dependency,
)
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestRest


class CatalogSettings(BaseSettings):
    label: str = "default"


class ProfileSchema(BaseSchema):
    username: str


basic = HTTPBasic()
oauth = OAuth2PasswordBearer(tokenUrl="token", scopes={"read": "Read"})
calls: list[str] = []


def label() -> str:
    calls.append("original")
    return "original"


def replacement(settings: CatalogSettings = Depends()) -> str:
    calls.append("replacement")
    return settings.label


def configured_label(settings: CatalogSettings = Depends()) -> str:
    return settings.label


async def guarded(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    prefix: str = NativeDepends(label),
) -> str:
    return f"{prefix}/{credentials.username}"


async def configured_guarded(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    prefix: str = NativeDepends(configured_label),
) -> str:
    return f"{prefix}/{credentials.username}"


async def oauth_guarded(
    token: Annotated[str, Security(oauth, scopes=["read"])],
) -> str:
    return token


@rest.get("/profile")
async def profile(
    value: Annotated[str, Security(guarded)],
    direct: str = NativeDepends(label),
) -> ProfileSchema:
    return ProfileSchema(username=f"{value}/{direct}")


@rest.get("/uncached")
async def uncached_profile(
    value: Annotated[str, Security(guarded)],
    direct: str = NativeDepends(label, use_cache=False),
) -> ProfileSchema:
    return ProfileSchema(username=f"{value}/{direct}")


@rest.get("/reverse")
async def reverse_profile(
    direct: Annotated[str, NativeDepends(label)],
    value: Annotated[str, Security(guarded)],
) -> ProfileSchema:
    return ProfileSchema(username=f"{value}/{direct}")


@rest.get("/configured")
async def configured_profile(
    value: Annotated[str, Security(configured_guarded)],
    direct: str = NativeDepends(configured_label),
) -> ProfileSchema:
    return ProfileSchema(username=f"{value}/{direct}")


@rest.get("/oauth")
async def oauth_profile(
    value: Annotated[str, Security(oauth_guarded)],
) -> ProfileSchema:
    return ProfileSchema(username=value)


class CatalogFacade(Facade): ...


def test_native_marker_with_invalid_implicit_provider_is_unchanged() -> None:
    # given
    parameter = Parameter(
        "value", Parameter.KEYWORD_ONLY, annotation=1, default=NativeDepends()
    )

    # when
    result = shared_dependency(parameter, {})

    # then
    assert result is parameter


@pytest.mark.asyncio
async def test_native_override_keeps_module_settings_and_cache() -> None:
    # given
    api = Rest()
    api.include(Module(CatalogFacade, CatalogSettings(label="module")))
    app = api.asgi(Boot(api))
    calls.clear()

    # when
    async with TestRest(app) as client:
        path = "/api/catalog/v0/profile"
        denied = await client.get(path)
        original = await client.get(path, auth=("Ada", "secret"))
        first_calls = calls.copy()
        calls.clear()
        app.dependency_overrides[label] = replacement
        overridden = await client.get(path, auth=("Ada", "secret"))
        overridden_calls = calls.copy()
        calls.clear()
        reverse = await client.get(
            "/api/catalog/v0/reverse", auth=("Ada", "secret")
        )
        reverse_calls = calls.copy()
        calls.clear()
        uncached = await client.get(
            "/api/catalog/v0/uncached", auth=("Ada", "secret")
        )
        uncached_calls = calls.copy()
        del app.dependency_overrides[label]
        restored = await client.get(path, auth=("Ada", "secret"))
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    # then
    assert denied.status_code == 401
    assert (
        original.json()
        == restored.json()
        == {"username": "original/Ada/original"}
    )
    assert (
        overridden.json()
        == reverse.json()
        == uncached.json()
        == {"username": "module/Ada/module"}
    )
    assert first_calls == ["original"]
    assert overridden_calls == ["replacement"]
    assert reverse_calls == ["replacement"]
    assert uncached_calls == ["replacement", "replacement"]
    assert schema["paths"]["/profile"]["get"]["security"] == [{"HTTPBasic": []}]


@pytest.mark.asyncio
async def test_native_security_override_uses_module_settings() -> None:
    # given
    async def override(
        credentials: Annotated[HTTPBasicCredentials, Security(basic)],
        settings: CatalogSettings = Depends(),
    ) -> str:
        return f"{settings.label}/{credentials.username}"

    api = Rest()
    api.include(Module(CatalogFacade, CatalogSettings(label="module")))
    app = api.asgi(Boot(api))
    app.dependency_overrides[guarded] = override

    # when
    async with TestRest(app) as client:
        denied = await client.get("/api/catalog/v0/profile")
        response = await client.get(
            "/api/catalog/v0/profile", auth=("Ada", "secret")
        )

    # then
    assert denied.status_code == 401
    assert response.json() == {"username": "module/Ada/original"}


@pytest.mark.asyncio
async def test_security_scheme_overrides_use_module_settings() -> None:
    # given
    async def override_basic(
        settings: CatalogSettings = Depends(),
    ) -> HTTPBasicCredentials:
        return HTTPBasicCredentials(username=settings.label, password="")

    async def override_oauth(
        scopes: SecurityScopes, settings: CatalogSettings = Depends()
    ) -> str:
        return f"{settings.label}/{'/'.join(scopes.scopes)}"

    api = Rest()
    api.include(Module(CatalogFacade, CatalogSettings(label="module")))
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        basic_denied = await client.get("/api/catalog/v0/profile")
        oauth_denied = await client.get("/api/catalog/v0/oauth")
        app.dependency_overrides[basic] = override_basic
        app.dependency_overrides[oauth] = override_oauth
        basic_response = await client.get("/api/catalog/v0/profile")
        oauth_response = await client.get("/api/catalog/v0/oauth")
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    # then
    assert basic_denied.status_code == oauth_denied.status_code == 401
    assert basic_response.json() == {"username": "original/module/original"}
    assert oauth_response.json() == {"username": "module/read"}
    assert schema["paths"]["/profile"]["get"]["security"] == [{"HTTPBasic": []}]
    assert schema["paths"]["/oauth"]["get"]["security"] == [
        {"OAuth2PasswordBearer": ["read"]}
    ]


@pytest.mark.asyncio
async def test_existing_module_dependency_override_is_cached() -> None:
    # given
    api = Rest()
    api.include(Module(CatalogFacade, CatalogSettings(label="module")))
    app = api.asgi(Boot(api))
    app.dependency_overrides[configured_label] = replacement
    calls.clear()

    # when
    async with TestRest(app) as client:
        response = await client.get(
            "/api/catalog/v0/configured", auth=("Ada", "secret")
        )

    # then
    assert response.json() == {"username": "module/Ada/module"}
    assert calls == ["replacement"]


@pytest.mark.asyncio
async def test_native_overrides_remain_local_to_each_host() -> None:
    # given
    ready = asyncio.Barrier(2)

    async def request(label_value: str) -> str:
        api = Rest()
        api.include(Module(CatalogFacade, CatalogSettings(label=label_value)))
        app = api.asgi(Boot(api))
        app.dependency_overrides[label] = replacement
        async with TestRest(app) as client:
            await ready.wait()
            response = await client.get(
                "/api/catalog/v0/profile", auth=("Ada", "secret")
            )
            return ProfileSchema.model_validate(response.json()).username

    # when
    first, second = await asyncio.gather(request("first"), request("second"))

    # then
    assert first == "first/Ada/first"
    assert second == "second/Ada/second"
