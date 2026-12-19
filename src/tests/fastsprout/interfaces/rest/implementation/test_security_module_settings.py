from typing import Annotated

import pytest
from fastapi.security import (
    HTTPBasic,
    HTTPBasicCredentials,
    OAuth2PasswordBearer,
    SecurityScopes,
)

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, DependencyInjector, Depends
from fastsprout.interfaces.rest import Request, Rest, Security, rest
from fastsprout.interfaces.rest.implementation.execution import (
    adapt_request_provider,
)
from fastsprout.modular import BaseSettings, Facade, Module
from fastsprout.testing.interfaces import TestRest


class CatalogSettings(BaseSettings):
    label: str = "default"


class ProfileSchema(BaseSchema):
    username: str


basic = HTTPBasic()
oauth = OAuth2PasswordBearer(
    tokenUrl="/token", scopes={"read": "Read", "write": "Write"}
)


async def guarded(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    settings: CatalogSettings = Depends(),
) -> ProfileSchema:
    return ProfileSchema(username=f"{settings.label}/{credentials.username}")


guarded_security = Security(guarded)


def label() -> str:
    return "default"


def request_labels(
    request: Request, first: str = Depends(label), second: str = Depends(label)
) -> ProfileSchema:
    return ProfileSchema(username=f"{first}/{second}{request.url.path}")


@rest.get("/labels")
async def labels(
    value: ProfileSchema = Depends(request_labels),
) -> ProfileSchema:
    return value


async def registered_guard(
    credentials: Annotated[HTTPBasicCredentials, Security(basic)],
    prefix: str = Depends(label),
) -> ProfileSchema:
    return ProfileSchema(username=f"{prefix}/{credentials.username}")


@rest.get("/registered-profile")
async def registered_profile(
    value: Annotated[ProfileSchema, Security(registered_guard)],
) -> ProfileSchema:
    return value


@rest.get("/profile")
async def profile(
    value: Annotated[ProfileSchema, Security(guarded)],
) -> ProfileSchema:
    return value


@rest.get("/profile-default")
async def profile_default(
    value: ProfileSchema = guarded_security,
) -> ProfileSchema:
    return value


async def scoped(
    scopes: SecurityScopes,
    token: Annotated[str, Security(oauth, scopes=["read"])],
    settings: CatalogSettings = Depends(),
) -> ProfileSchema:
    return ProfileSchema(username=f"{settings.label}/{'/'.join(scopes.scopes)}")


@rest.get("/scoped")
async def scoped_profile(
    value: Annotated[ProfileSchema, Security(scoped, scopes=["write"])],
) -> ProfileSchema:
    return value


@rest
class IdentityService:
    @rest.get("/service-profile")
    async def profile(
        self, value: Annotated[ProfileSchema, Security(guarded)]
    ) -> ProfileSchema:
        return value


class CatalogFacade(Facade):
    identity: IdentityService


class TestSecurityModuleSettings:
    def test_non_callable_nested_dependency_is_left_to_fastapi(self) -> None:
        # given
        def provider(value: object = Depends()) -> None:
            pass

        provider.__annotations__["value"] = 42

        # when
        result = adapt_request_provider(provider, None)

        # then
        assert result is provider

    @pytest.mark.asyncio
    async def test_registered_request_dependency_is_cached(self) -> None:
        # given
        calls: list[str] = []

        def replacement() -> str:
            calls.append("module")
            return "module"

        def configure(injector: DependencyInjector) -> None:
            injector.dependency_providers[label] = replacement

        api = Rest()
        api.include(
            Module(CatalogFacade, CatalogSettings(), configure=configure)
        )

        # when
        async with TestRest(api.asgi(Boot(api))) as client:
            response = await client.get("/api/catalog/v0/labels")

        # then
        assert response.json() == {
            "username": "module/module/api/catalog/v0/labels"
        }
        assert calls == ["module"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("registered_as_override", [False, True])
    async def test_registered_module_dependency_and_overrides(
        self, registered_as_override: bool
    ) -> None:
        # given
        injector = DependencyInjector()
        if registered_as_override:
            injector.dependency_overrides[label] = lambda: "module"
        else:
            injector.dependency_providers[label] = lambda: "module"

        def configure(target: DependencyInjector) -> None:
            target.dependency_providers.update(injector.dependency_providers)
            target.dependency_overrides = injector.dependency_overrides

        api = Rest()
        api.include(
            Module(CatalogFacade, CatalogSettings(), configure=configure)
        )
        app = api.asgi(Boot(api))

        # when
        async with TestRest(app) as client:
            path = "/api/catalog/v0/registered-profile"
            denied = await client.get(path)
            first = await client.get(path, auth=("Ada", "secret"))
            injector.dependency_overrides[label] = lambda: "core"
            second = await client.get(path, auth=("Ada", "secret"))
            app.dependency_overrides[label] = lambda: "native"
            third = await client.get(path, auth=("Ada", "secret"))
            del app.dependency_overrides[label]
            fourth = await client.get(path, auth=("Ada", "secret"))
            schema = (await client.get("/api/catalog/v0/openapi.json")).json()

        # then
        assert denied.status_code == 401
        assert [
            response.json() for response in (first, second, third, fourth)
        ] == [
            {"username": "module/Ada"},
            {"username": "core/Ada"},
            {"username": "native/Ada"},
            {"username": "core/Ada"},
        ]
        assert schema["paths"]["/registered-profile"]["get"]["security"] == [
            {"HTTPBasic": []}
        ]

    @pytest.mark.asyncio
    async def test_security_provider_on_service(self) -> None:
        # given
        api = Rest()
        api.include(Module(CatalogFacade, CatalogSettings(label="module")))

        # when
        async with TestRest(api.asgi(Boot(api))) as client:
            response = await client.get(
                "/api/catalog/v0/service-profile", auth=("Ada", "secret")
            )

        # then
        assert response.json() == {"username": "module/Ada"}

    @pytest.mark.asyncio
    @pytest.mark.parametrize("path", ["/profile", "/profile-default"])
    async def test_native_security_and_settings(self, path: str) -> None:
        # given
        api = Rest()
        api.include(Module(CatalogFacade, CatalogSettings(label="module")))

        # when
        async with TestRest(api.asgi(Boot(api))) as client:
            denied = await client.get(f"/api/catalog/v0{path}")
            allowed = await client.get(
                f"/api/catalog/v0{path}", auth=("Ada", "secret")
            )
            schema = (await client.get("/api/catalog/v0/openapi.json")).json()

        # then
        assert denied.status_code == 401
        assert allowed.json() == {"username": "module/Ada"}
        assert schema["paths"][path]["get"]["security"] == [{"HTTPBasic": []}]

    @pytest.mark.asyncio
    async def test_native_overrides_remain_available(self) -> None:
        # given
        api = Rest()
        api.include(Module(CatalogFacade, CatalogSettings(label="module")))
        app = api.asgi(Boot(api))

        async def replacement(
            credentials: Annotated[HTTPBasicCredentials, Security(basic)],
            settings: CatalogSettings = Depends(),
        ) -> ProfileSchema:
            return ProfileSchema(
                username=f"override/{settings.label}/{credentials.username}"
            )

        def replacement_settings() -> CatalogSettings:
            return CatalogSettings(label="other")

        # when
        async with TestRest(app) as client:
            app.dependency_overrides[guarded] = replacement
            first = await client.get(
                "/api/catalog/v0/profile", auth=("Ada", "secret")
            )
            app.dependency_overrides[CatalogSettings] = replacement_settings
            second = await client.get(
                "/api/catalog/v0/profile", auth=("Ada", "secret")
            )

        # then
        assert first.json() == {"username": "override/module/Ada"}
        assert second.json() == {"username": "override/other/Ada"}

    @pytest.mark.asyncio
    async def test_scopes_are_preserved(self) -> None:
        # given
        api = Rest()
        api.include(Module(CatalogFacade, CatalogSettings(label="module")))

        # when
        async with TestRest(api.asgi(Boot(api))) as client:
            response = await client.get(
                "/api/catalog/v0/scoped",
                headers={"Authorization": "Bearer token"},
            )
            schema = (await client.get("/api/catalog/v0/openapi.json")).json()

        # then
        assert response.json() == {"username": "module/write"}
        assert schema["paths"]["/scoped"]["get"]["security"] == [
            {"OAuth2PasswordBearer": ["write", "read"]}
        ]
