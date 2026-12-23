"""Check ownership of modules imported through a package attribute."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


@pytest.mark.parametrize("aliases", [False, True])
def test_module_objects_in_absolute_submodule_imports(
    package: Path, monkeypatch: pytest.MonkeyPatch, aliases: bool
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    for name in ("catalog", "orders"):
        (package / f"{name}.py").write_text(
            "from fastsprout.modular import Facade, Module\n"
            f"class {name.title()}(Facade): pass\n"
            f"module = Module({name.title()})\n"
        )
    suffix = " as owner" if aliases else ""
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        f"import {package.name}.catalog{suffix}\n"
        f"import {package.name}.orders{suffix}\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert lint(
        source, "--disable=all", "--enable=ambiguous-module-action"
    ) == [("ambiguous-module-action", 5)]


def test_absolute_imports_ignore_missing_and_independent_projects(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    child = package / "independent"
    child.mkdir()
    (child / "pyproject.toml").write_text("[project]\nname = 'independent'\n")
    (child / "__init__.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "class B(Facade): pass\n"
        "module = Module(B)\n"
    )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module\n"
        "import os\n"
        f"import {package.name}.missing\n"
        f"import {package.name}.independent\n"
        "class A(Facade): pass\n"
        "module = Module(A)\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action") == []
    )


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


@pytest.mark.parametrize("cyclic", [False, True])
@pytest.mark.parametrize("initializer", [False, True])
def test_module_objects_in_imported_submodules(
    package: Path,
    monkeypatch: pytest.MonkeyPatch,
    cyclic: bool,
    initializer: bool,
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    if initializer:
        (package / "__init__.py").write_text("from . import catalog, orders\n")
    for name in ("catalog", "orders"):
        other = "orders" if name == "catalog" else "catalog"
        imported = f"from . import {other}\n" if cyclic else ""
        (package / f"{name}.py").write_text(
            "from fastsprout.modular import Facade, Module\n"
            f"{imported}"
            f"class {name.title()}(Facade): pass\n"
            f"module = Module({name.title()})\n"
        )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from . import catalog, orders\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert lint(
        source, "--disable=all", "--enable=ambiguous-module-action"
    ) == [("ambiguous-module-action", 4)]


def test_package_attributes_do_not_import_same_named_submodules(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    (package / "__init__.py").write_text("catalog = None\norders = None\n")
    for name in ("catalog", "orders"):
        (package / f"{name}.py").write_text(
            "from fastsprout.modular import Facade, Module\n"
            f"class {name.title()}(Facade): pass\n"
            f"module = Module({name.title()})\n"
        )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from . import catalog, orders\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action") == []
    )


def test_aliased_submodules_reexported_from_package(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    (package / "__init__.py").write_text(
        "from . import catalog as c, orders as o\n"
    )
    for name in ("catalog", "orders"):
        (package / f"{name}.py").write_text(
            "from fastsprout.modular import Facade, Module\n"
            f"class {name.title()}(Facade): pass\n"
            f"module = Module({name.title()})\n"
        )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from . import c, o\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert lint(
        source, "--disable=all", "--enable=ambiguous-module-action"
    ) == [("ambiguous-module-action", 4)]


def test_missing_submodule_does_not_stop_ownership_checks(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module\n"
        "from . import absent\n"
        "class A(Facade): pass\n"
        "class B(Facade): pass\n"
        "a, b = Module(A), Module(B)\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert lint(
        source, "--disable=all", "--enable=ambiguous-module-action"
    ) == [("ambiguous-module-action", 8)]


def test_wildcard_import_does_not_stop_ownership_checks(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from . import *\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action") == []
    )


def test_imported_submodule_respects_project_boundary(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    child = package / "independent"
    child.mkdir()
    (child / "pyproject.toml").write_text("[project]\nname = 'independent'\n")
    (child / "__init__.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "class B(Facade): pass\n"
        "module = Module(B)\n"
    )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module\n"
        "from . import independent\n"
        "class A(Facade): pass\n"
        "module = Module(A)\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action") == []
    )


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
