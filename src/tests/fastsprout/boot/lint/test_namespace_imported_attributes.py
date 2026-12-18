"""Check ownership of modules imported through a package attribute."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


def test_module_objects_imported_as_attributes(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    (package / "bundle.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "class Catalog(Facade): pass\n"
        "class Orders(Facade): pass\n"
        "catalog = Module(Catalog)\n"
        "orders = Module(Orders)\n"
    )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from . import bundle\n"
        "catalog = bundle.catalog\n"
        "orders = bundle.orders\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert lint(
        source, "--disable=all", "--enable=ambiguous-module-action"
    ) == [("ambiguous-module-action", 6)]


def test_module_attributes_from_another_project_are_not_local(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    foreign = package.parent / "foreign"
    foreign.mkdir()
    (foreign / "__init__.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "class Catalog(Facade): pass\n"
        "class Orders(Facade): pass\n"
        "catalog = Module(Catalog)\n"
        "orders = Module(Orders)\n"
    )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "import foreign\n"
        "catalog = foreign.catalog\n"
        "orders = foreign.orders\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action") == []
    )


def test_local_attributes_reexporting_foreign_facades_are_not_owners(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    (package.parent / "foreign_facades.py").write_text(
        "from fastsprout.modular import Facade\n"
        "class Catalog(Facade): pass\n"
        "class Orders(Facade): pass\n"
    )
    (package / "bundle.py").write_text(
        "from foreign_facades import Catalog, Orders\n"
        "from fastsprout.modular import Module\n"
        "catalog = Module(Catalog)\n"
        "orders = Module(Orders)\n"
    )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from . import bundle\n"
        "catalog = bundle.catalog\n"
        "orders = bundle.orders\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action") == []
    )
