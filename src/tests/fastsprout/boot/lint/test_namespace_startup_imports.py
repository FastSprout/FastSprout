"""Diagnose unowned actions loaded alongside multiple modules."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


@pytest.mark.parametrize(
    "style", ["submodules", "members", "duplicate", "reexport", "transitive"]
)
@pytest.mark.parametrize("owner", ["none", "facade", "local"])
def test_startup_imports_of_actions_and_modules(
    package: Path, monkeypatch: pytest.MonkeyPatch, style: str, owner: str
) -> None:
    # given
    monkeypatch.syspath_prepend(str(package.parent))
    for name in ("catalog", "orders"):
        imported = (
            "from .actions import stats\n"
            if owner == "facade" and name == "catalog"
            else ""
        )
        exposed = (
            "    stats = staticmethod(stats)\n" if imported else "    pass\n"
        )
        (package / f"{name}.py").write_text(
            "from fastsprout.modular import Facade, Module\n"
            f"{imported}"
            f"class {name.title()}Facade(Facade):\n{exposed}"
            f"module = Module({name.title()}Facade)\n"
        )
    local = (
        "from fastsprout.modular import Facade, Module\n"
        "class LocalFacade(Facade): pass\n"
        "local = Module(LocalFacade)\n"
        if owner == "local"
        else ""
    )
    (package / "actions.py").write_text(
        "from fastsprout.interfaces.rest import rest\n"
        f"{local}"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )
    imports = (
        "from . import catalog, orders, actions\n"
        if style not in {"members", "reexport"}
        else "from .catalog import module as catalog\n"
        "from .orders import module as orders\n"
        "from .actions import stats\n"
    )
    if style == "duplicate":
        imports += "from . import actions, start\n"
    if style == "reexport":
        (package / "bundle.py").write_text(
            "from .actions import stats as quote\n"
        )
        (package / "bridge.py").write_text(
            "from .bundle import quote as stats\n"
        )
        imports = imports.replace(
            ".actions import stats", ".bridge import stats"
        )
    if style == "transitive":
        (package / "bundle.py").write_text("from .bridge import stats\n")
        (package / "bridge.py").write_text(
            "from .actions import stats\nfrom . import bundle\n"
        )
        imports = "from . import catalog, orders, bundle\n"
    source = package / "start.py"
    source.write_text(imports)

    # when
    messages = lint(source, "--disable=all", "--enable=ambiguous-module-action")

    # then
    line = 3 if style in {"members", "reexport"} else 1
    assert messages == (
        [("ambiguous-module-action", line)] if owner == "none" else []
    )


@pytest.mark.parametrize("external", [False, True])
def test_unresolvable_reexport_does_not_raise_an_ownership_error(
    package: Path, monkeypatch: pytest.MonkeyPatch, external: bool
) -> None:
    # given
    monkeypatch.syspath_prepend(str(package.parent))
    (package / "bundle.py").write_text(
        "from foreign_package import stats\n"
        if external
        else "from .bridge import stats\n"
    )
    (package / "bridge.py").write_text("from .bundle import stats\n")
    source = package / "start.py"
    source.write_text(
        "from fastsprout.modular import Facade, Module\n"
        "from .bundle import stats\n"
        "class A(Facade): pass\n"
        "class B(Facade): pass\n"
        "a, b = Module(A), Module(B)\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=ambiguous-module-action")

    # then
    assert messages == []
