"""Document errors raised by a FastAPI dependency and a REST action.

A required header validates the request. OpenAPI includes the 403 and 404
responses inferred from the dependency and action, without a responses map.
"""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import (
    HTTPException,
    Query,
    Request,
    Rest,
    rest,
)
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class WarehouseRequestSchema(BaseSchema):
    warehouse_id: int


class WarehouseSchema(BaseSchema):
    name: str


def require_region(request: Request) -> None:
    if request.headers.get("x-region") != "eu":
        raise HTTPException(403, "Region not served")


@rest
class WarehousesService:
    require_region: None = Depends(require_region)

    @rest.query
    async def warehouse(
        self, request: Annotated[WarehouseRequestSchema, Query()]
    ) -> WarehouseSchema:
        if request.warehouse_id != 1:
            raise HTTPException(404, "Warehouse not found")
        return WarehouseSchema(name=f"Warehouse {request.warehouse_id}")


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        forbidden = await client.get(
            "/api/01-errors-and-dependencies/v0/warehouses?warehouse_id=1",
            headers={"X-Region": "us"},
        )
        missing = await client.get(
            "/api/01-errors-and-dependencies/v0/warehouses?warehouse_id=2",
            headers={"X-Region": "eu"},
        )
        assert forbidden.status_code == 403
        assert missing.status_code == 404
        print(forbidden.status_code, missing.status_code)

        schema = await client.get(
            "/api/01-errors-and-dependencies/v0/openapi.json"
        )
        schema.raise_for_status()
        operation = schema.json()["paths"]["/warehouses"]["get"]
        print("OpenAPI responses:", sorted(operation["responses"]))


if __name__ == "__main__":
    asyncio.run(main())
