"""Check action declarations on module facades."""

from pathlib import Path
from unittest.mock import patch

import astroid
import pytest
from astroid.exceptions import AstroidError
from astroid.nodes import ClassDef

import fastsprout.boot.lint.modular as modular_lint
from fastsprout.boot.lint.modular_actions import is_facade_class
from tests.tools.test_pylint import lint


@pytest.mark.parametrize("declared", [True, False])
@pytest.mark.parametrize(
    ("binding", "expression", "returned_diagnostic"),
    [
        ("", "self._catalog._pricing", ("foreign-module-action-group", 15)),
        (
            "        group = self._catalog._pricing\n        alias = group\n",
            "alias",
            ("foreign-module-action-group", 17),
        ),
        (
            "        action = self._catalog._pricing.price\n",
            "action",
            ("foreign-module-action", 16),
        ),
        (
            "        group = self._catalog._pricing\n        group = object()\n",
            "group",
            None,
        ),
        ("        group = self._catalog._pricing.price()\n", "group", None),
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
    expected = [("foreign-module-action-group", 12)] if declared else []
    if declared and returned_diagnostic is not None:
        expected.append(returned_diagnostic)
    assert diagnostics == expected


@pytest.mark.parametrize("decorator", ["action", "native", "alias", "chain"])
def test_facade_action_method_is_reported(
    package: Path, decorator: str
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.actions import action, action as native\n"
        "from fastsprout.modular import Facade\n"
        "alias = action\n"
        "chain = alias\n"
        "class Catalog(Facade):\n"
        f"    @{decorator}\n"
        "    async def price(self): return 12\n"
    )

    # when
    result = lint(source, "--disable=all", "--enable=facade-action-method")

    # then
    assert result == [("facade-action-method", 7)]


@pytest.mark.parametrize(
    "decorators", [("action", "staticmethod"), ("staticmethod", "action")]
)
def test_static_facade_action_is_reported(
    package: Path, decorators: tuple[str, str]
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Facade\n"
        "class Catalog(Facade):\n"
        f"    @{decorators[0]}\n"
        f"    @{decorators[1]}\n"
        "    async def price(): return 12\n"
    )

    # when
    result = lint(source, "--disable=all", "--enable=facade-action-method")

    # then
    assert result == [("facade-action-method", 6)]


def test_unrelated_decorator_alias_is_allowed(package: Path) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.modular import Facade\n"
        "def decorate(value): return value\n"
        "alias = decorate\n"
        "class Catalog(Facade):\n"
        "    @alias\n"
        "    def describe(self): return 'catalog'\n"
    )

    # when
    result = lint(source, "--disable=all", "--enable=facade-action-method")

    # then
    assert result == []


def test_private_facade_action_is_reported(package: Path) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Facade\n"
        "class Catalog(Facade):\n"
        "    @action\n"
        "    async def _price(self): return 12\n"
    )

    # when
    result = lint(source, "--disable=all", "--enable=facade-action-method")

    # then
    assert result == [("facade-action-method", 5)]


def test_unrelated_indexed_decorator_is_allowed(package: Path) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.modular import Facade\n"
        "decorators = [lambda value: value]\n"
        "class Catalog(Facade):\n"
        "    @decorators[0]\n"
        "    def describe(self): return 'catalog'\n"
    )

    # when
    result = lint(source, "--disable=all", "--enable=facade-action-method")

    # then
    assert result == []


def test_invalid_base_classes_do_not_crash_the_checker(package: Path) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "class Broken(object, object):\n"
        "    @action\n"
        "    async def price(self): return 12\n"
    )

    # when
    result = lint(source, "--disable=all", "--enable=facade-action-method")

    # then
    assert result == []


def test_unresolvable_ancestors_do_not_crash_the_checker() -> None:
    # given
    owner = astroid.extract_node("class Broken: pass")
    assert isinstance(owner, ClassDef)

    # when
    with patch.object(owner, "ancestors", side_effect=AstroidError):
        result = is_facade_class(owner, set())

    # then
    assert not result


def test_separate_action_and_other_methods_are_allowed(package: Path) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.modular import Facade\n"
        "@action\n"
        "async def price(): return 12\n"
        "class Catalog(Facade):\n"
        "    price = price\n"
        "    def describe(self): return 'catalog'\n"
        "class Service:\n"
        "    @action\n"
        "    async def price(self): return 12\n"
    )

    # when
    result = lint(source, "--disable=all", "--enable=facade-action-method")

    # then
    assert result == []


@pytest.mark.parametrize("decorator", ["api.query", "api.get('/price')"])
def test_facade_interface_method_is_reported(
    package: Path, decorator: str
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest as api\n"
        "from fastsprout.modular import Facade\n"
        "class Catalog(Facade):\n"
        f"    @{decorator}\n"
        "    async def price(self): return 12\n"
    )

    # when
    result = lint(source, "--disable=all", "--enable=facade-action-method")

    # then
    assert result == [("facade-action-method", 5)]


@pytest.mark.parametrize("interface", ["cli", "web", "mcp", "events"])
def test_facade_interface_declaration_is_reported(
    package: Path, interface: str
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        f"from fastsprout.interfaces.{interface} import {interface} as adapter\n"
        "from fastsprout.modular import Facade\n"
        "class Catalog(Facade):\n"
        "    @adapter\n"
        "    async def price(self): return 12\n"
    )

    # when
    result = lint(source, "--disable=all", "--enable=facade-action-method")

    # then
    assert result == [("facade-action-method", 5)]


def test_structural_facade_from_entry_point_is_checked(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "class Catalog:\n"
        "    @action\n"
        "    async def price(self): return 12\n"
    )
    monkeypatch.setattr(
        modular_lint,
        "facade_names",
        lambda _: {f"{package.name}.catalog.Catalog", "catalog.Catalog"},
    )

    # when
    result = lint(source, "--disable=all", "--enable=facade-action-method")

    # then
    assert result == [("facade-action-method", 4)]
