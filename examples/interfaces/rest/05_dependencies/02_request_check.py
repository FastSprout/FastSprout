"""Check a FastAPI request before calling a REST action.

Declare the dependency on the service to check each request.
"""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import HTTPException, Request, Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


def require_request_id(request: Request) -> None:
    if not request.headers.get("x-request-id", "").strip():
        raise HTTPException(400, "Missing X-Request-ID")


class ItemNamesSchema(BaseSchema):
    names: list[str]


@rest
class ItemsService:
    require_request_id: None = Depends(require_request_id)

    @rest.query
    async def names(self) -> ItemNamesSchema:
        return ItemNamesSchema(names=["Notebook", "Pen"])


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        rejected = await client.get("/api/02-request-check/v0/items")
        assert rejected.status_code == 400
        print(rejected.status_code, rejected.json())

        accepted = await client.get(
            "/api/02-request-check/v0/items",
            headers={"X-Request-ID": "example-1"},
        )
        accepted.raise_for_status()
        print(accepted.status_code, accepted.json())


if __name__ == "__main__":
    asyncio.run(main())
