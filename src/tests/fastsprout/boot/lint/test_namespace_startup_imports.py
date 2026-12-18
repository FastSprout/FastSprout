"""Diagnose unowned actions loaded alongside multiple modules."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


@pytest.mark.parametrize("style", ["submodules", "members", "duplicate"])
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
        if style != "members"
        else "from .catalog import module as catalog\n"
        "from .orders import module as orders\n"
        "from .actions import stats\n"
    )
    if style == "duplicate":
        imports += "from . import actions, start\n"
    source = package / "start.py"
    source.write_text(imports)

    # when
    messages = lint(source, "--disable=all", "--enable=ambiguous-module-action")

    # then
    line = 3 if style == "members" else 1
    assert messages == (
        [("ambiguous-module-action", line)] if owner == "none" else []
    )
