"""Inject a request-aware class into a service."""

import asyncio

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import REST, Request, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestREST


class RequestDetails:
    def __init__(self, request: Request) -> None:
        self.request_id = request.headers.get("x-request-id", "unknown")


class StatusSchema(BaseSchema):
    request_id: str


@rest
class StatusService:
    details: RequestDetails = Depends()

    @rest.query
    async def status(self) -> StatusSchema:
        return StatusSchema(request_id=self.details.request_id)


async def main() -> None:
    api = REST()
    api.include(Module.from_namespace(__name__))
    async with TestREST(api.asgi(Boot(api))) as client:
        response = await client.get(
            "/api/06-class-dependency/v0/status",
            headers={"x-request-id": "abc"},
        )
        response.raise_for_status()
        print(response.json())


if __name__ == "__main__":
    asyncio.run(main())
