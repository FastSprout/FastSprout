"""Check shared actions and groups exposed by facade properties."""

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


GROUP = "foreign-module-action-group"
ACTION = "foreign-module-action"


@pytest.mark.parametrize("declared", [True, False])
@pytest.mark.parametrize(
    ("binding", "expression", "returned_diagnostic"),
    [
        ("", "self._catalog._pricing", (GROUP, 15)),
        (
            "        group = self._catalog._pricing\n        alias = group\n",
            "alias",
            (GROUP, 17),
        ),
        (
            "        action = self._catalog._pricing.price\n",
            "action",
            (ACTION, 16),
        ),
        (
            "        group = self._catalog._pricing\n        group = object()\n",
            "group",
            None,
        ),
        ("        group = self._catalog._pricing.price()\n", "group", None),
        ("", "self._catalog._pricing if flag else None", (GROUP, 15)),
        ("", "None if flag else self._catalog._pricing", (GROUP, 15)),
        ("", "self._catalog._pricing if True else None", (GROUP, 15)),
        ("", "self._catalog._pricing if False else None", None),
        (
            "        group = self._catalog._pricing\n",
            "group if flag else None",
            (GROUP, 16),
        ),
        (
            "",
            "self._catalog._pricing if flag else self._catalog._pricing",
            (GROUP, 15),
        ),
        ("", "(group := self._catalog._pricing)", (GROUP, 15)),
    ],
)
def test_inline_modules_reject_foreign_groups(
    package: Path,
    declared: bool,
    binding: str,
    expression: str,
    returned_diagnostic: tuple[str, int] | None,
) -> None:
    # given
    source = package / "inline.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Facade, Module\n"
        "@action\n"
        "class PricingService:\n"
        "    async def price(self) -> int: return 1\n"
        "class Catalog(Facade):\n"
        "    def __init__(self): self._pricing = PricingService()\n"
        "class Consumer(Facade):\n"
        "    pricing: PricingService\n"
        "    def __init__(self, catalog: Catalog):\n"
        "        self._catalog = catalog\n"
        "        self.pricing = catalog._pricing\n"
        "    @property\n"
        "    def group(self) -> PricingService:\n"
        f"{binding}"
        f"        return {expression}\n"
        "catalog = Module(Catalog)\n"
        + ("consumer = Module(Consumer)\n" if declared else "")
        + "raise AssertionError('The linter must not run application code')\n"
    )
    # when
    diagnostics = lint(
        source,
        "--disable=all",
        "--enable=foreign-module-action-group,foreign-module-action",
    )
    # then
    expected = [(GROUP, 12)] if declared else []
    if declared and returned_diagnostic is not None:
        expected.append(returned_diagnostic)
    assert diagnostics == expected
