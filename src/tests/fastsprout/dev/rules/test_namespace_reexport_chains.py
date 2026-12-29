"""Check ownership through module re-export chains."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


def write_modules(package: Path) -> None:
    for name in ("catalog", "orders"):
        (package / f"{name}.py").write_text(
            "from fastsprout.modular import Facade, Module\n"
            f"class {name.title()}Facade(Facade): pass\n"
            f"module = Module({name.title()}Facade)\n"
        )
    (package / "bundle.py").write_text(
        "from .catalog import module as catalog\n"
        "from .orders import module as orders\n"
    )


@pytest.mark.parametrize("through_root", [False, True])
def test_ambiguous_modules_through_reexports(
    package: Path, monkeypatch: pytest.MonkeyPatch, through_root: bool
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    write_modules(package)
    if through_root:
        (package / "__init__.py").write_text(
            "from .bundle import catalog, orders\n"
        )
        module = package.name
    else:
        module = f"{package.name}.bundle"
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        f"from {module} import catalog, orders\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert lint(
        source, "--disable=all", "--enable=ambiguous-module-action"
    ) == [("ambiguous-module-action", 4)]


def test_cyclic_reexports_do_not_crash_lint(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    (package / "bundle.py").write_text("from .loop import catalog\n")
    (package / "loop.py").write_text("from .bundle import catalog\n")
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from .bundle import catalog\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action") == []
    )


def test_reexports_can_reach_a_parent_package(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.syspath_prepend(str(package.parent))
    write_modules(package)
    nested = package / "nested"
    nested.mkdir()
    (nested / "__init__.py").write_text("")
    (nested / "bundle.py").write_text(
        "from ..catalog import module as catalog\n"
        "from ..orders import module as orders\n"
    )
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from .nested.bundle import catalog, orders\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert lint(
        source, "--disable=all", "--enable=ambiguous-module-action"
    ) == [("ambiguous-module-action", 4)]
