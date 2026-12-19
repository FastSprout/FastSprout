"""Core dependencies retain their owner when they contain native security."""

from inspect import Parameter, Signature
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
from fastsprout.core import BaseSchema, DependencyInjector, Depends
from fastsprout.interfaces.rest import Header, Request, Rest, Security, rest
from fastsprout.interfaces.rest.implementation.providers import core_safe
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestRest


class CatalogSettings(BaseSettings):
    label: str = "default"


class ProfileSchema(BaseSchema):
    username: str


basic = HTTPBasic()
oauth = OAuth2PasswordBearer(tokenUrl="token", scopes={"read": "Read"})
injectors: list[DependencyInjector] = []


def label(settings: CatalogSettings = Depends()) -> str:
    return settings.label


async def guarded(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    prefix: str = Depends(label),
) -> ProfileSchema:
    return ProfileSchema(username=f"{prefix}/{credentials.username}")


async def plain_guard(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
) -> ProfileSchema:
    return ProfileSchema(username=credentials.username)


async def oauth_guard(
    scopes: SecurityScopes,
    token: Annotated[str, Security(oauth, scopes=["read"])],
    settings: CatalogSettings = Depends(),
) -> ProfileSchema:
    return ProfileSchema(
        username=f"{settings.label}/{token}/{'/'.join(scopes.scopes)}"
    )


def configure(injector: DependencyInjector) -> None:
    injectors.append(injector)


@rest.get("/profile")
async def profile(
    value: Annotated[ProfileSchema, Depends(guarded)],
) -> ProfileSchema:
    return value


@rest.get("/mixed")
async def mixed(
    core: Annotated[ProfileSchema, Depends(plain_guard)],
    native: Annotated[ProfileSchema, NativeDepends(plain_guard)],
) -> ProfileSchema:
    return ProfileSchema(username=f"{core.username}/{native.username}")


@rest.get("/oauth")
async def oauth_profile(
    value: Annotated[ProfileSchema, Depends(oauth_guard)],
) -> ProfileSchema:
    return value


class CatalogFacade(Facade): ...


def test_request_with_default_requires_native_resolution() -> None:
    # given
    parameter = Parameter(
        "request", Parameter.KEYWORD_ONLY, annotation=Request, default=None
    )

    def provider() -> None: ...

    vars(provider)["__signature__"] = Signature([parameter])

    # when
    result = core_safe(provider, None)

    # then
    assert not result


@pytest.mark.asyncio
async def test_core_security_settings_and_nested_overrides() -> None:
    # given
    api = Rest()
    api.include(
        Module(
            CatalogFacade, CatalogSettings(label="module"), configure=configure
        )
    )
    app = api.asgi(Boot(api))

    def native_label() -> str:
        return "native"

    def header_label(
        value: Annotated[str, Header(alias="X-Label")] = "fallback",
    ) -> str:
        return value

    def request_label(request: Request) -> str:
        return request.headers["X-Label"]

    # when
    async with TestRest(app) as client:
        path = "/api/catalog/v0/profile"
        denied = await client.get(path)
        initial = await client.get(path, auth=("Ada", "secret"))
        app.dependency_overrides[label] = native_label
        native_override = await client.get(path, auth=("Ada", "secret"))
        injectors[-1].dependency_overrides[label] = header_label
        header_override = await client.get(
            path, auth=("Ada", "secret"), headers={"X-Label": "header"}
        )
        injectors[-1].dependency_overrides[label] = request_label
        request_override = await client.get(
            path, auth=("Ada", "secret"), headers={"X-Label": "request"}
        )
        del injectors[-1].dependency_overrides[label]
        del app.dependency_overrides[label]
        restored = await client.get(path, auth=("Ada", "secret"))
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    # then
    assert denied.status_code == 401
    assert [
        response.json()
        for response in (
            initial,
            native_override,
            header_override,
            request_override,
            restored,
        )
    ] == [
        {"username": "module/Ada"},
        {"username": "module/Ada"},
        {"username": "header/Ada"},
        {"username": "request/Ada"},
        {"username": "module/Ada"},
    ]
    assert schema["paths"]["/profile"]["get"]["security"] == [{"HTTPBasic": []}]


@pytest.mark.asyncio
async def test_core_and_native_overrides_remain_separate() -> None:
    # given
    async def native_override() -> ProfileSchema:
        return ProfileSchema(username="native")

    async def core_override() -> ProfileSchema:
        return ProfileSchema(username="core")

    api = Rest()
    api.include(Module(CatalogFacade, configure=configure))
    app = api.asgi(Boot(api))
    app.dependency_overrides[plain_guard] = native_override

    # when
    async with TestRest(app) as client:
        path = "/api/catalog/v0/mixed"
        denied = await client.get(path)
        native = await client.get(path, auth=("Ada", "secret"))
        injectors[-1].dependency_overrides[plain_guard] = core_override
        both = await client.get(path, auth=("Ada", "secret"))
        del app.dependency_overrides[plain_guard]
        core = await client.get(path, auth=("Ada", "secret"))

    # then
    assert denied.status_code == 401
    assert native.json() == {"username": "Ada/native"}
    assert both.json() == {"username": "core/native"}
    assert core.json() == {"username": "core/Ada"}


@pytest.mark.asyncio
async def test_core_security_preserves_oauth_scopes() -> None:
    # given
    async def override_token(scopes: SecurityScopes) -> str:
        return "/".join(scopes.scopes)

    api = Rest()
    api.include(Module(CatalogFacade, CatalogSettings(label="module")))
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        path = "/api/catalog/v0/oauth"
        denied = await client.get(path)
        accepted = await client.get(
            path, headers={"Authorization": "Bearer token"}
        )
        app.dependency_overrides[oauth] = override_token
        overridden = await client.get(path)
        schema = (await client.get("/api/catalog/v0/openapi.json")).json()

    # then
    assert denied.status_code == 401
    assert accepted.json() == {"username": "module/token/"}
    assert overridden.json() == {"username": "module/read/"}
    assert schema["paths"]["/oauth"]["get"]["security"] == [
        {"OAuth2PasswordBearer": ["read"]}
    ]
