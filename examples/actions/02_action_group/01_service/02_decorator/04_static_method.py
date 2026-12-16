"""Run an action dependency before a static service method."""

import asyncio

from fastsprout.actions import action
from fastsprout.core import BaseSchema, Depends


def audit() -> None:
    print("Calculating price")


class PriceRequestSchema(BaseSchema):
    quantity: int


class PriceSchema(BaseSchema):
    amount: int


@action
class PricesService:
    @action(dependencies=[Depends(audit)])
    @staticmethod
    async def calculate(request: PriceRequestSchema) -> PriceSchema:
        return PriceSchema(amount=request.quantity * 12)


async def main() -> None:
    print(await PricesService().calculate(PriceRequestSchema(quantity=3)))


if __name__ == "__main__":
    asyncio.run(main())
