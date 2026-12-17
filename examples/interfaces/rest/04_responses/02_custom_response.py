"""Return a custom FastAPI response from a versioned REST action.

Set `response_class` to document the media type. The returned response owns
the body and headers, and FastSprout still runs the action in its module.
FastAPI validates the request ID before the action copies it to the response.
"""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import UUID, BaseSchema, Field
from fastsprout.interfaces.rest import Header, ResponseSchema, Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest


class InventoryHeadersSchema(BaseSchema):
    x_request_id: Field[UUID] = Field(alias="x-request-id")


class InventoryCsvResponseSchema(ResponseSchema):
    media_type = "text/csv"


@rest
class InventoryService:
    @rest.get("/inventory.csv", response_class=InventoryCsvResponseSchema)
    async def export(
        self, headers: Annotated[InventoryHeadersSchema, Header()]
    ) -> InventoryCsvResponseSchema:
        return InventoryCsvResponseSchema(
            "item,quantity\nNotebook,12\n",
            headers={
                "Content-Disposition": 'attachment; filename="inventory.csv"',
                "X-Request-ID": str(headers.x_request_id),
            },
        )


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        request_id = "00000000-0000-4000-8000-000000000001"
        response = await client.get(
            "/api/02-custom-response/v0/inventory.csv",
            headers={"X-Request-ID": request_id},
        )
        response.raise_for_status()
        assert response.headers["x-request-id"] == request_id
        invalid = await client.get(
            "/api/02-custom-response/v0/inventory.csv",
            headers={"X-Request-ID": "invalid"},
        )
        assert invalid.status_code == 422
        print(response.headers["content-type"])
        print(response.headers["content-disposition"])
        print(response.headers["x-request-id"])
        print(response.text, end="")

        schema = (
            await client.get("/api/02-custom-response/v0/openapi.json")
        ).json()
        route = schema["paths"]["/inventory.csv"]["get"]
        assert "text/csv" in route["responses"]["200"]["content"]


if __name__ == "__main__":
    asyncio.run(main())
