"""Implement an interface that receives a module's public actions.

Run: uv run --extra boot python examples/boot/action_adapter.py
"""

import asyncio
from collections.abc import Iterable
from inspect import isawaitable

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.boot.implementation import ModuleSelection
from fastsprout.interfaces.common import BoundAction
from fastsprout.modular import Facade, Module


@action
class Prices:
    async def price(self) -> int:
        return 12


class Catalog(Facade):
    prices: Prices


class Console(ModuleSelection):
    async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
        for item in actions:
            result = item.action()
            if isawaitable(result):
                result = await result
            print(f"{item.name}: {result}")


async def main() -> None:
    console = Console()
    console.include(Module(Catalog))
    await Boot(console).run()


if __name__ == "__main__":
    asyncio.run(main())
