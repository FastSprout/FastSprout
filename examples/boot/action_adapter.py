"""Implement an interface that receives a module's actions.

Run: uv run --extra boot python examples/boot/action_adapter.py
"""

import asyncio
from typing import Awaitable, Iterable

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.boot.implementation import ModuleSelection
from fastsprout.core import BaseSchema
from fastsprout.interfaces.common import BoundAction
from fastsprout.modular import Module


class PriceSchema(BaseSchema):
    amount: int


@action
class PricesService:
    @action
    async def price(self) -> PriceSchema:
        return PriceSchema(amount=12)


class Console(ModuleSelection):
    async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
        for item in actions:
            result = item.action()
            if isinstance(result, Awaitable):
                result = await result
            print(f"{item.name}: {result}")


async def main() -> None:
    console = Console()
    console.include(Module.from_namespace(__name__))
    await Boot(console).run()


if __name__ == "__main__":
    asyncio.run(main())
