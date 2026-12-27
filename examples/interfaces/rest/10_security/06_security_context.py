"""Share an action context with native HTTP security."""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Context, Depends
from fastsprout.interfaces.rest import (
    REST,
    HTTPAuthorizationCredentials,
    HTTPBearer,
    HTTPException,
    Security,
    rest,
)
from fastsprout.modular import BaseSettings, Module
from fastsprout.testing.interfaces import TestREST


class CatalogSettings(BaseSettings):
    tenant: str = "demo"


class RequestContextSchema(BaseSchema):
    tenant: str


class AccountSchema(BaseSchema):
    tenant: str
    name: str


bearer = HTTPBearer()


def request_context(
    settings: CatalogSettings = Depends(),
) -> RequestContextSchema:
    return RequestContextSchema(tenant=settings.tenant)


def authorize(
    credentials: Annotated[HTTPAuthorizationCredentials, Security(bearer)],
    context: RequestContextSchema = Context(request_context),
) -> AccountSchema:
    if credentials.credentials != "example":
        raise HTTPException(403)
    return AccountSchema(tenant=context.tenant, name="Ada")


@rest.get("/account")
async def account(
    user: Annotated[AccountSchema, Security(authorize)],
    context: RequestContextSchema = Context(request_context),
) -> AccountSchema:
    return AccountSchema(tenant=context.tenant, name=user.name)


async def main() -> None:
    api = REST()
    api.include(Module.from_namespace(__name__, CatalogSettings()))
    async with TestREST(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/06-security-context/v0/account",
            headers={"Authorization": "Bearer example"},
        )
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
