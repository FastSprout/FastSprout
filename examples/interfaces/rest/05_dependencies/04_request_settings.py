"""Use module settings in a request dependency."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Request, Rest, rest
from fastsprout.modular import BaseSettings, Module
from fastsprout.testing.interfaces import TestRest


class CatalogSettings(BaseSettings):
    name: str = "Catalog"


class GreetingSchema(BaseSchema):
    message: str


def greeting(
    request: Request, settings: CatalogSettings = Depends()
) -> GreetingSchema:
    visitor = request.headers.get("x-visitor", "guest")
    return GreetingSchema(message=f"{settings.name}: hello, {visitor}")


@rest.query
async def greet(result: GreetingSchema = Depends(greeting)) -> GreetingSchema:
    return result


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__, CatalogSettings(name="Books")))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/04-request-settings/v0/greet", headers={"x-visitor": "Ada"}
        )
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
