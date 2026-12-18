"""Discover already loaded actions from the module's installed package."""

import importlib
import sys
from importlib.metadata import Distribution
from pathlib import Path
from textwrap import dedent
from types import ModuleType

import pytest

from fastsprout.boot import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest
from fastsprout.modular.implementation.package_discovery import (
    package_namespaces,
)
from fastsprout.testing.interfaces import TestRest


def load_fixture(name: str) -> ModuleType:
    # The package is created in the test's temporary directory.
    return importlib.import_module(name)  # pylint: disable=lazy-import


def test_distribution_without_source_records_keeps_facade_namespace(
    tmp_path: Path,
) -> None:
    info = tmp_path / "editable-1.dist-info"
    info.mkdir()
    (info / "RECORD").write_text("editable-1.dist-info/METADATA,,\n")
    namespace = ModuleType("editable_example")

    assert package_namespaces(namespace, Distribution.at(info)) == (namespace,)


@pytest.mark.parametrize("reexport", [False, True])
async def test_installed_module_discovers_loaded_package_actions(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, reexport: bool
) -> None:
    package = tmp_path / "inventory_example"
    package.mkdir()
    files = {
        "__init__.py": "",
        "facade.py": (
            "from external_facade import InventoryFacade\n"
            if reexport
            else "from fastsprout.modular import Facade\nclass InventoryFacade(Facade): ...\n"
        ),
        "actions.py": dedent("""
            from fastsprout.core import BaseSchema, Depends
            from fastsprout.interfaces.rest import rest
            from .settings import Settings

            @rest.get("/stock")
            async def stock(settings: Settings = Depends()) -> int:
                return settings.quantity

            class PriceSchema(BaseSchema):
                amount: int

            @rest
            class PricingService:
                @rest.query
                async def price(self, settings: Settings = Depends()) -> PriceSchema:
                    return PriceSchema(amount=settings.quantity)
        """),
        "settings.py": "from pydantic_settings import BaseSettings\nclass Settings(BaseSettings):\n    quantity: int = 7\n",
        "module.py": dedent("""
            from fastsprout.modular import Module
            from . import actions
            from .facade import InventoryFacade
            from .settings import Settings

            module = Module(InventoryFacade, Settings(quantity=12))
        """),
        "orders.py": dedent("""
            from fastsprout.modular import Facade, Module

            class OrdersFacade(Facade): ...
            orders = Module(OrdersFacade)
        """),
        "unloaded.py": "raise RuntimeError('must not be imported')\n",
    }
    for name, contents in files.items():
        (package / name).write_text(contents, encoding="utf-8")
    info = tmp_path / "inventory_example-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: inventory-example\nVersion: 1.0\n",
        encoding="utf-8",
    )
    (info / "entry_points.txt").write_text(
        "[fastsprout.modules]\ninventory = inventory_example.facade:InventoryFacade\n"
        "[fastsprout.implementations]\ninventory = inventory_example.module:module\n",
        encoding="utf-8",
    )
    (info / "RECORD").write_text(
        "".join(f"inventory_example/{name},,\n" for name in files),
        encoding="utf-8",
    )
    (tmp_path / "external_facade.py").write_text(
        "from fastsprout.modular import Facade\n"
        "class InventoryFacade(Facade): ...\n"
        "from fastsprout.interfaces.rest import rest\n"
        '@rest.get("/foreign")\n'
        "async def foreign() -> int: return 99\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    load_fixture("external_facade")
    module = load_fixture("inventory_example.module").module
    api = Rest()
    api.include(module)

    try:
        async with TestRest(api.asgi(Boot(api))) as client:
            response = await client.get("/api/inventory-example/v1/stock")
            price = await client.get("/api/inventory-example/v1/pricing")
            foreign = await client.get("/api/inventory-example/v1/foreign")
        assert response.status_code == 200
        assert response.json() == 12
        assert price.json() == {"amount": 12}
        assert foreign.status_code == 404
        assert "inventory_example.unloaded" not in sys.modules

        load_fixture("inventory_example.orders")
        app = api.asgi(Boot(api))
        with pytest.raises(FastSproutError, match=r"ambiguous.*stock"):
            async with app.router.lifespan_context(app):
                pass
    finally:
        sys.modules.pop("external_facade", None)
        for name in tuple(sys.modules):
            if name == "inventory_example" or name.startswith(
                "inventory_example."
            ):
                sys.modules.pop(name, None)
