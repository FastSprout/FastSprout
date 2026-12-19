"""Use module settings in a FastAPI security dependency."""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
    HTTPException,
    Rest,
    Security,
    rest,
)
from fastsprout.modular import BaseSettings, Module
from fastsprout.testing.interfaces import TestRest

bearer = HTTPBearer()


class CatalogSettings(BaseSettings):
    token: str = "demo-token"


class AccountSchema(BaseSchema):
    name: str


def access_token(settings: CatalogSettings = Depends()) -> str:
    return settings.token


def authorize(
    credentials: Annotated[HTTPAuthorizationCredentials, Security(bearer)],
    token: str = Depends(access_token),
) -> AccountSchema:
    if credentials.credentials != token:
        raise HTTPException(403)
    return AccountSchema(name="account")


@rest.get("/account")
async def account(
    user: Annotated[AccountSchema, Security(authorize)],
) -> AccountSchema:
    return user


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__, CatalogSettings()))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/02-security-settings/v0/account",
            headers={"Authorization": "Bearer demo-token"},
        )
        response.raise_for_status()
        print(response.json())
        rejected = await client.get("/api/02-security-settings/v0/account")
        print(rejected.status_code)


if __name__ == "__main__":
    asyncio.run(main())
