from typing import Annotated

import pytest
from fastapi.security import (
    HTTPBasic,
    HTTPBasicCredentials,
    OAuth2PasswordBearer,
    SecurityScopes,
)

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Rest, Security, rest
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
