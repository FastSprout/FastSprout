"""Require a bearer token with FastAPI security dependencies."""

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
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest

bearer = HTTPBearer()


class AccountSchema(BaseSchema):
    name: str


def authorize(
    credentials: Annotated[HTTPAuthorizationCredentials, Security(bearer)],
) -> None:
    if credentials.credentials != "demo-token":
        raise HTTPException(403)


@rest.get("/account", dependencies=[Depends(authorize)])
async def account() -> AccountSchema:
    return AccountSchema(name="account")


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/01-bearer/v0/account",
            headers={"Authorization": "Bearer demo-token"},
        )
        response.raise_for_status()
        print(response.json())
        response = await client.get("/api/01-bearer/v0/account")
        print(response.status_code)


if __name__ == "__main__":
    asyncio.run(main())
