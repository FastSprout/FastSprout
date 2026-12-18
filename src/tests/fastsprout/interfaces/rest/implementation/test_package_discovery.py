"""Discover already loaded actions from the module's installed package."""

import importlib
import json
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


@pytest.mark.parametrize(
    "metadata", [None, "null", '{"dir_info": {"editable": false}}']
)
def test_distribution_without_source_records_keeps_facade_namespace(
    tmp_path: Path,
    metadata: str | None,
) -> None:
    info = tmp_path / "editable-1.dist-info"
    info.mkdir()
    (info / "RECORD").write_text("editable-1.dist-info/METADATA,,\n")
    if metadata is not None:
        (info / "direct_url.json").write_text(metadata, encoding="utf-8")
    namespace = ModuleType("editable_example")

    assert package_namespaces(namespace, Distribution.at(info)) == (namespace,)


@pytest.mark.parametrize(
    "metadata",
    [
        "{",
        '{"dir_info": {"editable": true}}',
        '{"dir_info": {"editable": true}, "url": "https://example.com"}',
        '{"dir_info": {"editable": true}, "url": "https://["}',
    ],
)
def test_invalid_editable_metadata_raises_framework_error(
    tmp_path: Path, metadata: str
) -> None:
    info = tmp_path / "editable-1.dist-info"
    info.mkdir()
    (info / "direct_url.json").write_text(metadata, encoding="utf-8")

    with pytest.raises(
        FastSproutError, match="Invalid editable distribution metadata"
    ):
        package_namespaces(
            ModuleType("editable_example"), Distribution.at(info)
        )


def test_editable_namespace_without_entry_point(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    info = tmp_path / "editable-1.dist-info"
    info.mkdir()
    (info / "direct_url.json").write_text(
        json.dumps({"url": tmp_path.as_uri(), "dir_info": {"editable": True}}),
        encoding="utf-8",
    )
    facade = ModuleType("editable_example.facade")
    facade.__file__ = str(tmp_path / "facade.py")
    actions = ModuleType("editable_example.actions")
    actions.__file__ = str(tmp_path / "actions.py")
    monkeypatch.setitem(sys.modules, facade.__name__, facade)
    monkeypatch.setitem(sys.modules, actions.__name__, actions)

    assert set(package_namespaces(facade, Distribution.at(info))) == {
        facade,
        actions,
    }


@pytest.mark.parametrize(
    ("reexport", "editable"),
    [(False, False), (True, False), (False, True), (True, True)],
)
async def test_installed_module_discovers_loaded_package_actions(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    reexport: bool,
    editable: bool,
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
        "_editable_inventory_finder.py,,\n"
        if editable
        else "".join(f"inventory_example/{name},,\n" for name in files),
        encoding="utf-8",
    )
    if editable:
        (tmp_path / "_editable_inventory_finder.py").write_text(
            "", encoding="utf-8"
        )
        (info / "direct_url.json").write_text(
            json.dumps(
                {"url": tmp_path.as_uri(), "dir_info": {"editable": True}}
            ),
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
    rogue = ModuleType("inventory_example.rogue")
    rogue.__file__ = str(tmp_path.parent / "foreign_action.py")
    exec(
        "from fastsprout.interfaces.rest import rest\n"
        '@rest.get("/rogue")\n'
        "async def rogue() -> int: return 99\n",
        vars(rogue),
    )
    monkeypatch.setitem(sys.modules, rogue.__name__, rogue)
    api = Rest()
    api.include(module)

    try:
        async with TestRest(api.asgi(Boot(api))) as client:
            response = await client.get("/api/inventory-example/v1/stock")
            price = await client.get("/api/inventory-example/v1/pricing")
            foreign = await client.get("/api/inventory-example/v1/foreign")
            outside = await client.get("/api/inventory-example/v1/rogue")
        assert response.status_code == 200
        assert response.json() == 12
        assert price.json() == {"amount": 12}
        assert foreign.status_code == 404
        assert outside.status_code == 404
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
