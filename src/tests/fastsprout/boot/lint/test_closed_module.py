"""Check calls to known service actions after leaving a module."""

from pathlib import Path

from tests.tools.test_pylint import lint


def test_call_after_module_context_is_reported(package: Path) -> None:
    source = package / "closed.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Facade, Module as UseModule\n"
        "@action\n"
        "class PricesService:\n"
        "    @action\n"
        "    async def price(self) -> int: return 1\n"
        "    def utility(self) -> int: return 2\n"
        "class Catalog(Facade):\n"
        "    prices: PricesService\n"
        "async def use():\n"
        "    async with UseModule(Catalog) as catalog:\n"
        "        await catalog.prices.price()\n"
        "    await catalog.prices.price()\n"
        "    catalog.prices.utility()\n"
    )
    assert lint(source, "--disable=all", "--enable=closed-module-action") == [
        ("closed-module-action", 13)
    ]


def test_unknown_or_reassigned_facades_are_not_reported(package: Path) -> None:
    source = package / "unknown.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Facade, Module\n"
        "@action\n"
        "class PricesService:\n"
        "    @action\n"
        "    async def price(self) -> int: return 1\n"
        "class Catalog(Facade):\n"
        "    prices = PricesService()\n"
        "async def use(other):\n"
        "    async with Module(Catalog) as catalog:\n"
        "        await catalog.prices.price()\n"
        "    catalog = other\n"
        "    await catalog.prices.price()\n"
        "    async with other as unknown:\n"
        "        pass\n"
        "    await unknown.prices.price()\n"
    )
    assert not lint(source, "--disable=all", "--enable=closed-module-action")


def test_assigned_service_and_unknown_fields(package: Path) -> None:
    source = package / "assigned.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Facade, Module\n"
        "@action\n"
        "class PricesService:\n"
        "    @action\n"
        "    async def price(self) -> int: return 1\n"
        "class Catalog(Facade):\n"
        "    prices = PricesService()\n"
        "    for unknown in (): pass\n"
        "async def use():\n"
        "    async with Module(Catalog) as catalog:\n"
        "        pass\n"
        "    await catalog.prices.price()\n"
        "    await catalog.missing.price()\n"
        "    await catalog.unknown.price()\n"
    )
    assert lint(source, "--disable=all", "--enable=closed-module-action") == [
        ("closed-module-action", 13)
    ]


def test_error_assertion_is_allowed_in_tests(package: Path) -> None:
    source = package / "test_example.py"
    source.write_text(
        "import pytest\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import FastSproutError\n"
        "from fastsprout.modular import Facade, Module\n"
        "@action\n"
        "class PricesService:\n"
        "    @action\n"
        "    async def price(self) -> int: return 1\n"
        "class Catalog(Facade):\n"
        "    prices: PricesService\n"
        "async def test_closed():\n"
        "    async with Module(Catalog) as catalog:\n"
        "        pass\n"
        "    with pytest.raises(FastSproutError):\n"
        "        await catalog.prices.price()\n"
        "    await catalog.prices.price()\n"
    )
    assert lint(source, "--disable=all", "--enable=closed-module-action") == [
        ("closed-module-action", 16)
    ]


def test_saved_group_and_action_are_reported(package: Path) -> None:
    source = package / "saved.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Facade, Module\n"
        "@action\n"
        "class PricesService:\n"
        "    @action\n"
        "    async def price(self) -> int: return 1\n"
        "class Catalog(Facade):\n"
        "    prices: PricesService\n"
        "async def use():\n"
        "    async with Module(Catalog) as catalog:\n"
        "        prices = catalog.prices\n"
        "        price = prices.price\n"
        "        await price()\n"
        "    await prices.price()\n"
        "    await price()\n"
    )
    assert lint(source, "--disable=all", "--enable=closed-module-action") == [
        ("closed-module-action", 14),
        ("closed-module-action", 15),
    ]
