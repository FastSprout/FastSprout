"""Check ownership of action files under facade module declarations."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


@pytest.mark.parametrize("exposed", [False, True])
def test_parent_facades_do_not_claim_unowned_actions(
    package: Path, monkeypatch: pytest.MonkeyPatch, exposed: bool
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    (package / "__init__.py").write_text(
        "from fastsprout.modular import Module\n"
        "from .facades import CatalogFacade, OrdersFacade\n"
        "catalog = Module(CatalogFacade)\n"
        "orders = Module(OrdersFacade)\n"
    )
    (package / "facades.py").write_text(
        "from fastsprout.modular import Facade\n"
        + ("from .actions import stats\n" if exposed else "")
        + "class CatalogFacade(Facade):\n"
        + ("    stats = stats\n" if exposed else "    pass\n")
        + "class OrdersFacade(Facade): pass\n"
    )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    expected = [] if exposed else [("ambiguous-module-action", 3)]
    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action")
        == expected
    )


def test_parent_facades_do_not_cross_project_boundary(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    (package / "__init__.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "class CatalogFacade(Facade): pass\n"
        "class OrdersFacade(Facade): pass\n"
        "catalog = Module(CatalogFacade)\n"
        "orders = Module(OrdersFacade)\n"
    )
    child = package / "independent"
    child.mkdir()
    (child / "__init__.py").write_text("")
    (child / "pyproject.toml").write_text("[project]\nname = 'independent'\n")
    source = child / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action") == []
    )


def test_parent_facades_preserve_a_local_action_owner(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    (package / "__init__.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "from .actions import CatalogFacade\n"
        "class OrdersFacade(Facade): pass\n"
        "catalog = Module(CatalogFacade)\n"
        "orders = Module(OrdersFacade)\n"
    )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade\n"
        "class CatalogFacade(Facade): pass\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action") == []
    )


def test_parent_reexports_two_modules_from_separate_files(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    (package / "__init__.py").write_text(
        "from .catalog import module as catalog\n"
        "from .orders import module as orders\n"
    )
    for name in ("catalog", "orders"):
        (package / f"{name}.py").write_text(
            "from fastsprout.modular import Facade, Module\n"
            f"class {name.title()}Facade(Facade): pass\n"
            f"module = Module({name.title()}Facade)\n"
        )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert lint(
        source, "--disable=all", "--enable=ambiguous-module-action"
    ) == [("ambiguous-module-action", 3)]


def test_action_file_imports_two_module_instances(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    for name in ("catalog", "orders"):
        (package / f"{name}.py").write_text(
            "from fastsprout.modular import Facade, Module\n"
            f"class {name.title()}Facade(Facade): pass\n"
            f"module = Module({name.title()}Facade)\n"
        )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from .catalog import module as catalog\n"
        "from .orders import module as orders\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert lint(
        source, "--disable=all", "--enable=ambiguous-module-action"
    ) == [("ambiguous-module-action", 5)]


def test_reexported_external_facade_is_not_a_local_owner(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    (package.parent / "foreign_facade.py").write_text(
        "from fastsprout.modular import Facade\n"
        "class ForeignFacade(Facade): pass\n"
    )
    (package / "__init__.py").write_text(
        "from .catalog import module as catalog\n"
        "from .foreign import module as foreign\n"
    )
    (package / "catalog.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "class CatalogFacade(Facade): pass\n"
        "module = Module(CatalogFacade)\n"
    )
    (package / "foreign.py").write_text(
        "from fastsprout.modular import Module\n"
        "from foreign_facade import ForeignFacade\n"
        "module = Module(ForeignFacade)\n"
    )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )
    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action") == []
    )


def test_missing_reexport_does_not_crash_action_lint(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    (package / "__init__.py").write_text(
        "from .missing import module as missing\n"
    )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )
    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action") == []
    )


@pytest.mark.parametrize("independent", [False, True])
def test_reexported_nested_module_respects_project_boundary(
    package: Path, monkeypatch: pytest.MonkeyPatch, independent: bool
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    (package / "__init__.py").write_text(
        "from .catalog import module as catalog\n"
        "from .nested.orders import module as orders\n"
    )
    (package / "catalog.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "class CatalogFacade(Facade): pass\n"
        "module = Module(CatalogFacade)\n"
    )
    nested = package / "nested"
    nested.mkdir()
    (nested / "__init__.py").write_text("")
    if independent:
        (nested / "pyproject.toml").write_text("[project]\nname = 'nested'\n")
    (nested / "orders.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "class OrdersFacade(Facade): pass\n"
        "module = Module(OrdersFacade)\n"
    )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )
    expected = [] if independent else [("ambiguous-module-action", 3)]
    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action")
        == expected
    )
