"""Use native HTTP security inside a FastSprout dependency."""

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


class CatalogSettings(BaseSettings):
    token: str = "demo-token"


class AccountSchema(BaseSchema):
    name: str


bearer = HTTPBearer()


def authorize(
    credentials: Annotated[HTTPAuthorizationCredentials, Security(bearer)],
    settings: CatalogSettings = Depends(),
) -> AccountSchema:
    if credentials.credentials != settings.token:
        raise HTTPException(403)
    return AccountSchema(name="account")


@rest.get("/account")
async def account(user: AccountSchema = Depends(authorize)) -> AccountSchema:
    return user


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__, CatalogSettings()))
    async with TestRest(api.asgi(Boot(api))) as client:
        path = "/api/05-core-dependency/v0/account"
        response = await client.get(
            path, headers={"Authorization": "Bearer demo-token"}
        )
        print(response.json())
        rejected = await client.get(
            path, headers={"Authorization": "Bearer invalid"}
        )
        print(rejected.status_code)


if __name__ == "__main__":
    asyncio.run(main())
