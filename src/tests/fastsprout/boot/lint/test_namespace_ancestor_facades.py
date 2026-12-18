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
