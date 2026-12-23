"""Exercise module-owned settings through installed facade dependencies."""

import asyncio
from pathlib import Path
from textwrap import dedent

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import FastSproutError
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module
from .test_runtime import Adapter, Declaration


async def test_installed_groups_keep_their_own_settings(
    installed_modules: Path,
) -> None:
    # given
    (installed_modules / "example_a.py").write_text(
        dedent("""\
            from pydantic_settings import BaseSettings
            from fastsprout.actions import action
            from fastsprout.core import Depends, inject_depends
            from fastsprout.modular import Facade, Module

            class Settings(BaseSettings):
                increment: int = 0

            events = []

            async def resource(settings: Settings = Depends()):
                events.append(('open', settings.increment))
                try:
                    yield 100 + settings.increment
                finally:
                    current = await inject_depends.aresolve(Depends(), Settings)
                    events.append(('close', current.increment))

            @action
            class Pricing:
                @staticmethod
                async def price(value: int = Depends(resource)) -> int:
                    return value

            class Public(Facade):
                pricing: Pricing
                def __init__(self):
                    self.pricing = Pricing()
                    self.saved_price = self.pricing.price

            module = Module(Public, Settings(increment=7))
            """)
    )
    (installed_modules / "example_b.py").write_text(
        dedent("""\
            from pydantic_settings import BaseSettings
            from fastsprout.actions import action
            from fastsprout.core import Depends
            from fastsprout.modular import Facade, Module
            from example_a import Public as Catalog

            class Settings(BaseSettings):
                increment: int = 0

            @action
            class Orders:
                def __init__(self, catalog: Catalog):
                    self.catalog = catalog
                async def quote(self, settings: Settings = Depends()) -> int:
                    return await self.catalog.saved_price() + settings.increment

            class Public(Facade):
                orders: Orders
                def __init__(self, catalog: Catalog = Depends()):
                    self.orders = Orders(catalog)

            module = Module(Public, Settings(increment=11))
            """)
    )
    catalog = load_installed_module("example_a")
    orders = load_installed_module("example_b")

    class OrdersAdapter(Adapter):
        def __init__(self, module: Declaration) -> None:
            super().__init__(module)
            self.results: list[int] = []

        async def __call__(self, host: Hostable) -> None:
            public = host.get(orders.Public)
            self.results = await asyncio.gather(
                *(public.orders.quote() for _ in range(8))
            )

            class Reexport(Facade):
                pricing: object

                def __init__(self) -> None:
                    self.pricing = public.orders.catalog.pricing

            with pytest.raises(FastSproutError, match="already owned"):
                async with Module(Reexport):
                    pytest.fail("A group was exposed by another module")

    first, second = OrdersAdapter(orders.module), OrdersAdapter(orders.module)

    # when
    await Boot(first, second).run()

    # then
    assert first.results == second.results == [118] * 8
    assert first.modules == second.modules == (orders.module,)
    assert catalog.events.count(("open", 7)) == 16
    assert catalog.events.count(("close", 7)) == 16
