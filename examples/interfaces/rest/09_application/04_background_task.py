"""Run a background task after returning a REST response."""

import asyncio
from typing import Annotated

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import BackgroundTasks, Query, Rest, rest
from fastsprout.modular import Module
from fastsprout.testing.interfaces import TestRest

sent: list[str] = []


def send_receipt(order: str) -> None:
    sent.append(order)


class OrderRequestSchema(BaseSchema):
    order: str


class OrderAcceptedSchema(BaseSchema):
    status: str


@rest.post("/orders")
async def create(
    request: Annotated[OrderRequestSchema, Query()],
    background: BackgroundTasks,
) -> OrderAcceptedSchema:
    background.add_task(send_receipt, request.order)
    return OrderAcceptedSchema(status="accepted")


async def main() -> None:
    api = Rest()
    api.include(Module.from_namespace(__name__))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/04-background-task/v0/orders", params={"order": "notebook"}
        )
        response.raise_for_status()
        print(response.json())
        assert sent == ["notebook"]
        print("Receipts:", sent)


if __name__ == "__main__":
    asyncio.run(main())
