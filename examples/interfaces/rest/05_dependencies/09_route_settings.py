"""Authorize REST service routes using module settings."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import HTTPException, Request, Rest, rest
from fastsprout.modular import BaseSettings, Module
from fastsprout.testing.interfaces import TestRest


class CatalogSettings(BaseSettings):
    api_key: str = "example-key"


class ItemsSchema(BaseSchema):
    names: list[str]


def authorize(request: Request, settings: CatalogSettings = Depends()) -> None:
    if request.headers.get("x-api-key") != settings.api_key:
        raise HTTPException(status_code=403, detail="Invalid API key")


@rest(dependencies=[Depends(authorize)])
class ItemsService:
    @rest.query
    async def names(self) -> ItemsSchema:
        return ItemsSchema(names=["Notebook", "Pen"])


async def main() -> None:
    api = Rest()
    api.include(
        Module.from_namespace(__name__, CatalogSettings(api_key="secret"))
    )
    async with TestRest(api.asgi(Boot(api))) as client:
        path = "/api/09-route-settings/v0/items"
        denied = await client.get(path)
        allowed = await client.get(path, headers={"x-api-key": "secret"})
        print(denied.status_code)
        print(allowed.json())


if __name__ == "__main__":
    asyncio.run(main())
