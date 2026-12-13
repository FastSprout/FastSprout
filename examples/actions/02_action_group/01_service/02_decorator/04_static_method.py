"""Run an action dependency before a static service method."""

import asyncio

from fastsprout.actions import action
from fastsprout.core import Depends


def audit() -> None:
    print("Calculating price")


@action
class Prices:
    @action(dependencies=[Depends(audit)])
    @staticmethod
    async def calculate(quantity: int) -> int:
        return quantity * 12


async def main() -> None:
    print(await Prices().calculate(3))


if __name__ == "__main__":
    asyncio.run(main())
