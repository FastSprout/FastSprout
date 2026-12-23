"""Check module capability re-exports without importing provider code."""

import sys
from pathlib import Path

import pytest

from tests.tools.test_pylint import lint

ACTION = "foreign-module-action"
ACTION_GROUP = "foreign-module-action-group"


@pytest.mark.parametrize(
    ("action_import", "decorator"),
    [
        ("from fastsprout.actions import action as group", "group"),
        ("from fastsprout.actions import action\nalias = action", "alias"),
        (
            "from fastsprout.actions import action\nalias = action\nchain = alias",
            "chain",
        ),
        ("import fastsprout.actions as actions", "actions.action"),
        ("import fastsprout.actions", "fastsprout.actions.action"),
        ("from fastsprout import actions", "actions.action"),
    ],
)
@pytest.mark.parametrize(
    ("field", "assignment", "expected"),
    [
        ("self.pricing", "catalog._internal", [(ACTION_GROUP, 8)]),
        (
            "self.pricing",
            "getattr(catalog, 'pricing')",
            [("foreign-module-action-group", 8)],
        ),
        (
            "self.pricing",
            "bind(getattr(self._catalog, 'quote'), 1)",
            [("foreign-module-action", 8)],
        ),
        ("self.pricing", "getattr(catalog, 'count')", []),
        ("self.pricing", "getattr(catalog, catalog.count)", []),
        ("shadowed", "getattr(catalog, 'pricing')", []),
        (
            "self.pricing",
            "catalog.pricing_property",
            [("foreign-module-action-group", 8)],
        ),
        ("self.pricing", "catalog.count_property", []),
        ("self.pricing", "catalog.quote", [(ACTION, 8)]),
        (
            "self.pricing",
            "bind(catalog.quote, 1)",
            [("foreign-module-action", 8)],
        ),
        (
            "self.pricing",
            "bind(bind(self._catalog.purchase))",
            [("foreign-module-action", 8)],
        ),
        ("self.pricing", "bind(catalog.plain)", []),
        ("self.pricing", "bind(catalog.quote())", []),
        ("self.pricing", "catalog.read", [(ACTION, 8)]),
        ("self.pricing", "catalog.purchase", [(ACTION, 8)]),
        (
            "self.pricing",
            "self._catalog.pricing",
            [("foreign-module-action-group", 8)],
        ),
        ("self.pricing", "self._catalog.quote", [(ACTION, 8)]),
        (
            "self.pricing",
            "catalog.pricing.price",
            [("foreign-module-action", 8)],
        ),
        (
            "self.pricing",
            "catalog.service",
            [("foreign-module-action-group", 8)],
        ),
        (
            "self.pricing",
            "catalog.service.price",
            [("foreign-module-action", 8)],
        ),
        (
            "self.pricing",
            "catalog.records",
            [("foreign-module-action-group", 8)],
        ),
        (
            "self.pricing",
            "catalog.records.scan",
            [("foreign-module-action", 8)],
        ),
        (
            "self.pricing",
            "catalog.records.list",
            [("foreign-module-action", 8)],
        ),
        (
            "self.pricing",
            "catalog.records.create",
            [("foreign-module-action", 8)],
        ),
        ("self.pricing", "catalog.records.list()", []),
        ("self.pricing", "catalog.records.source", []),
        ("self.pricing", "catalog.service.plain", []),
        (
            "self.pricing",
            "bind(self._catalog.pricing_property.price)",
            [("foreign-module-action", 8)],
        ),
        ("self.pricing", "catalog.pricing._private", []),
        ("self.pricing", "catalog.pricing.missing", []),
        ("self.pricing", "catalog.missing", []),
        ("self.pricing", "unknown.pricing", []),
        ("self.pricing", "self._missing.pricing", []),
        ("self.pricing", "self._catalog.pricing()", []),
        ("self.pricing", "(lambda value: value)(catalog.pricing)", []),
        (
            "self.pricing",
            "catalog.pricing_lambda",
            [("foreign-module-action-group", 8)],
        ),
        ("self.pricing", "catalog.pricing_lambda.price()", []),
        ("self.pricing", "catalog.unknown_property", []),
        ("self.pricing", "catalog.invalid_group.price", []),
        ("self.pricing", "catalog.pricing.plain", []),
        ("self.pricing", "catalog.pricing.deferred", []),
        ("self.pricing", "self._catalog.pricing.price()", []),
        ("self.pricing", "self._catalog.count", []),
        ("self.pricing", "Pricing()", []),
        ("self.pricing", "catalog.count", []),
        ("self.pricing", "catalog.plain", []),
        ("self._pricing", "catalog.pricing", []),
        ("self._pricing", "catalog.quote", []),
        ("property", "self._catalog._internal", [(ACTION_GROUP, 9)]),
        ("property", "self._catalog.quote", [("foreign-module-action", 9)]),
        ("property", "self._catalog.pricing.price", [(ACTION, 9)]),
        ("property", "getattr(self._catalog, 'pricing')", [(ACTION_GROUP, 9)]),
        ("property", "self._catalog.count", []),
        ("property", "self._catalog.pricing.price()", []),
        ("property", "Pricing()", []),
        ("cached_property", "self._catalog.pricing", [(ACTION_GROUP, 9)]),
        ("cached_property", "self._catalog.quote", [(ACTION, 9)]),
        ("cached_property", "self._catalog.cached", [(ACTION_GROUP, 9)]),
        ("cached_property", "self._catalog.count", []),
        ("cached_property", "self._catalog.pricing.price()", []),
        ("inferred_property", "self._catalog.pricing", [(ACTION_GROUP, 9)]),
        ("inferred_cached", "self._catalog.quote", [(ACTION, 9)]),
        ("inferred_property", "self._catalog.count", []),
        ("inherited_property", "self._catalog.pricing", [(ACTION_GROUP, 10)]),
        ("ambiguous_binding", "self._catalog.pricing", []),
        ("computed_binding", "self._catalog.pricing", []),
        ("private_property", "self._catalog.pricing", []),
    ],
)
def test_module_capability_reexport(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    action_import: str,
    decorator: str,
    field: str,
    assignment: str,
    expected: list[tuple[str, int]],
) -> None:
    # given
    monkeypatch.syspath_prepend(str(tmp_path))
    for role in ("provider", "consumer"):
        name = f"{tmp_path.name}_{role}"
        (tmp_path / name).mkdir()
        (tmp_path / name / "__init__.py").write_text("__all__ = []\n")
        info = tmp_path / f"{name}-0.1.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(f"Name: {name}\nVersion: 0.1\n")
        entry = "api:Catalog" if role == "provider" else "facade:Public"
        (info / "entry_points.txt").write_text(
            f"[fastsprout.modules]\n{role} = {name}.{entry}\n"
            f"nested = {name}.facade:Public.private\n"
            f"unavailable = {name}.missing:Public\n"
        )
    provider = f"{tmp_path.name}_provider"
    (tmp_path / provider / "api.py").write_text(
        "from .facade import Public as Catalog\n"
        "raise AssertionError('The linter must not load this entry point')\n"
    )
    (tmp_path / provider / "facade.py").write_text(
        "from fastsprout.actions import Action, DataS, Service\n"
        "from functools import cached_property\n"
        f"{action_import}\n"
        "from fastsprout.core import Schema\n"
        "__all__ = ['Public', 'Pricing']\n"
        f"@{decorator}\n"
        "async def read(): pass\n"
        f"@{decorator}\n"
        "class Pricing:\n"
        "    async def price(self): return 1\n"
        "    def plain(self): return 1\n"
        "    @property\n"
        "    async def deferred(self): return 1\n"
        f"@{decorator}\n"
        "class InvalidPricing(Pricing, Pricing): pass\n"
        "class PricingService(Service):\n"
        "    async def price(self): return 1\n"
        "    def plain(self): return 1\n"
        "class Records(DataS):\n"
        "    async def scan(self): return []\n"
        "class Purchase(Action[Schema, Schema]):\n"
        "    async def __call__(self, value): return value\n"
        "shared_pricing = Pricing()\n"
        "class Public:\n"
        "    read = read\n"
        "    pricing: Pricing\n"
        "    pricing_lambda = property(lambda self: shared_pricing)\n"
        "    unknown_property = property(lambda self: missing_value)\n"
        "    def __init__(self):\n"
        "        self.pricing = shared_pricing\n"
        "        self._internal = Pricing()\n"
        "        self.invalid_group = InvalidPricing()\n"
        "        self.service = PricingService()\n"
        "        self.records = Records()\n"
        "        self.count = 1\n"
        "        self.purchase = Purchase()\n"
        "    @property\n"
        "    def pricing_property(self) -> Pricing: return self.pricing\n"
        "    @cached_property\n"
        "    def cached(self) -> Pricing: return self.pricing\n"
        "    @property\n"
        "    def count_property(self) -> int: return self.count\n"
        f"    @{decorator}()\n"
        "    async def quote(self): pass\n"
        "    async def plain(self): pass\n"
    )
    target = tmp_path / f"{tmp_path.name}_consumer" / "facade.py"
    dependency_binding = {
        "ambiguous_binding": "        self._catalog = catalog\n" * 2,
        "computed_binding": "        self._catalog = Catalog()\n",
    }.get(field, "        self._catalog = catalog\n")
    inherited = field == "inherited_property"
    parent = "class Contract: pricing: Pricing\n" if inherited else ""
    declaration = (
        f"from {provider}.facade import Public as Catalog, Pricing\n"
        "from functools import cached_property, partial as bind\n"
        f"{parent}class Public{'(Contract)' if inherited else ''}:\n"
        "    pricing: Pricing\n"
        "    _pricing: Pricing\n"
        "    def __init__(self, *, catalog: Catalog):\n"
        f"{dependency_binding}"
    )
    if field in {
        "property",
        "cached_property",
        "private_property",
        "inferred_property",
        "inferred_cached",
        "inherited_property",
    }:
        name = "_pricing" if field == "private_property" else "pricing"
        decorator_name = (
            "cached_property"
            if field in {"cached_property", "inferred_cached"}
            else "property"
        )
        result = (
            "" if field.startswith("inferred_") or inherited else " -> Pricing"
        )
        declaration = declaration.replace("    pricing: Pricing\n", "")
        declaration += (
            f"    @{decorator_name}\n"
            f"    def {name}(self){result}:\n"
            f"        return {assignment}\n"
        )
    elif field == "shadowed":
        declaration += (
            "        getattr = lambda source, name: Pricing()\n"
            f"        self.pricing = {assignment}\n"
        )
    else:
        destination: dict[str, str] = {
            "ambiguous_binding": "self.pricing",
            "computed_binding": "self.pricing",
        }
        declaration += (
            f"        {destination.get(field, field)} = {assignment}\n"
        )
    target.write_text(declaration + "\n__all__ = ['Public']\n")

    # when
    diagnostics = lint(
        target,
        "--disable=all",
        "--enable=foreign-module-action-group,foreign-module-action",
    )

    # then
    assert diagnostics == expected
    assert f"{provider}.api" not in sys.modules
