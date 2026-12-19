"""Use a module dependency in a REST security provider."""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, DependencyInjector, Depends
from fastsprout.interfaces.rest import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
    HTTPException,
    Rest,
    Security,
    rest,
)
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest

bearer = HTTPBearer()


class AccountSchema(BaseSchema):
    name: str


def access_token() -> str:
    return "default-token"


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


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[access_token] = lambda: "demo-token"


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__, configure=configure))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/03-module-dependency/v0/account",
            headers={"Authorization": "Bearer demo-token"},
        )
        response.raise_for_status()
        print(response.json())
        rejected = await client.get(
            "/api/03-module-dependency/v0/account",
            headers={"Authorization": "Bearer invalid"},
        )
        print(rejected.status_code)


if __name__ == "__main__":
    asyncio.run(main())
