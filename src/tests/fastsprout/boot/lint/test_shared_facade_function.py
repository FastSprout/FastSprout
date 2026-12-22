"""Detect shared function actions returned by structural properties."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


@pytest.mark.parametrize(
    ("decoration", "body", "base", "reported"),
    [
        ("@action", "return label", "", True),
        ("@rest.query", "return label", "", True),
        ("@action", "value = label\n        return value", "", True),
        ("@action", "return alias", "", True),
        ("@action", "return wrapped", "", False),
        ("@action", "return loop", "", False),
        ("@action", "return label", "(Facade)", False),
        ("", "return label", "", False),
        ("@action", "return 1", "", False),
        ("@custom\n@action", "return label", "", False),
    ],
)
def test_shared_function_returned_by_facade_property(
    package: Path, decoration: str, body: str, base: str, reported: bool
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module\n"
        "def custom(value): return value\n"
        f"{decoration}\n"
        "async def label(): return 'label'\n"
        "alias = label\n"
        "wrapped = custom(label)\n"
        "loop = loop\n"
        f"class Catalog{base}:\n"
        "    @property\n"
        f"    def read(self):\n        {body}\n"
        "Module(Catalog)\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=shared-facade-action")

    # then
    assert [symbol for symbol, _ in messages] == (
        ["shared-facade-action"] if reported else []
    )


@pytest.mark.parametrize("imported", [True, False])
def test_shared_function_imported_from_another_module(
    package: Path, monkeypatch: pytest.MonkeyPatch, imported: bool
) -> None:
    # given
    monkeypatch.syspath_prepend(str(package))
    (package / "facade_lint_actions.py").write_text(
        "from fastsprout.actions import action\n"
        "@action\nasync def label(): return 'label'\n"
    )
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.modular import Module\n"
        + (
            "from facade_lint_actions import label\n"
            if imported
            else "import facade_lint_actions\n"
        )
        + "class Catalog:\n"
        + "    @property\n"
        + (
            "    def read(self): return label\n"
            if imported
            else "    def read(self): return facade_lint_actions.label\n"
        )
        + "Module(Catalog)\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=shared-facade-action")

    # then
    assert [symbol for symbol, _ in messages] == ["shared-facade-action"]
