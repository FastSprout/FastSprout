"""Diagnose interface declarations with no unique module owner."""

from pathlib import Path

import pytest
from astroid import extract_node
from astroid.nodes import NodeNG

import fastsprout.boot.lint.namespace as namespace
from tests.tools.test_pylint import lint


def test_ambiguous_interface_action_is_reported(package: Path) -> None:
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module as Package\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
        "class CatalogFacade(Facade): pass\n"
        "class OrdersFacade(Facade): pass\n"
        "catalog = Package(CatalogFacade)\n"
        "orders = Package(OrdersFacade)\n"
    )

    assert lint(
        source, "--disable=all", "--enable=ambiguous-module-action"
    ) == [("ambiguous-module-action", 4)]


def test_explicit_facade_action_has_an_owner(package: Path) -> None:
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
        "class CatalogFacade(Facade):\n"
        "    stats = stats\n"
        "class OrdersFacade(Facade): pass\n"
        "catalog = Module(CatalogFacade)\n"
        "orders = Module(OrdersFacade)\n"
    )

    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action") == []
    )


def test_one_module_has_an_unambiguous_action(package: Path) -> None:
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
        "class CatalogFacade(Facade): pass\n"
        "catalog = Module(CatalogFacade)\n"
    )

    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action") == []
    )


@pytest.mark.parametrize(
    ("declarations", "expected"),
    [
        ("catalog = Module.from_namespace(__name__)\n", []),
        (
            "catalog = Module.from_namespace(__name__)\n"
            "orders = Module.from_namespace(__name__)\n",
            [("ambiguous-module-action", 4)],
        ),
        (
            "class CatalogFacade(Facade): pass\n"
            "catalog = Module(CatalogFacade)\n"
            "orders = Module.from_namespace(__name__)\n",
            [("ambiguous-module-action", 4)],
        ),
        (
            "catalog = Module.from_namespace('elsewhere')\n"
            "orders = Module.from_namespace(__name__)\n",
            [],
        ),
    ],
)
def test_namespace_module_ownership(
    package: Path, declarations: str, expected: list[tuple[str, int]]
) -> None:
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n" + declarations
    )

    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action")
        == expected
    )


@pytest.mark.parametrize(
    ("declarations", "facade", "expected"),
    [
        ("@rest.query\nasync def stats() -> None: pass\n", "stats = stats", []),
        (
            "@rest.query\nasync def stats() -> None: pass\n"
            "stats = rest.query(stats)\n",
            "stats = stats",
            [],
        ),
        (
            "@rest\nclass StatsService:\n"
            "    @rest.query\n    async def stats(self) -> None: pass\n",
            "stats: StatsService",
            [],
        ),
        (
            "@rest\nclass StatsService:\n"
            "    @rest.query\n    async def stats(self) -> None: pass\n",
            "stats: StatsService\n    other: StatsService",
            [],
        ),
        (
            "@rest\nclass StatsService:\n"
            "    @rest.query\n    async def stats(self) -> None: pass\n"
            "class OuterService:\n    inner: StatsService\n",
            "outer: OuterService",
            [],
        ),
        (
            "@rest\nclass StatsService:\n"
            "    @rest.query\n    async def stats(self) -> None: pass\n",
            "@property\n    def stats(self) -> StatsService: ...",
            [],
        ),
        (
            "@rest.query\nasync def stats() -> None: pass\n",
            "def method(self) -> stats: ...",
            [("ambiguous-module-action", 4)],
        ),
        (
            "@rest.query\nasync def stats() -> None: pass\nalias = alias\n",
            "value = alias",
            [("ambiguous-module-action", 4)],
        ),
        (
            "@rest.query\nasync def stats() -> None: pass\n"
            "first = second\nsecond = first\n",
            "value = second",
            [("ambiguous-module-action", 4)],
        ),
    ],
)
def test_facade_ownership_is_followed_through_fields(
    package: Path,
    declarations: str,
    facade: str,
    expected: list[tuple[str, int]],
) -> None:
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module\n"
        + declarations
        + "class CatalogFacade(Facade):\n    "
        + facade
        + "\nclass OrdersFacade(Facade): pass\n"
        + "catalog: Module = Module(CatalogFacade)\n"
        + "orders = Module(OrdersFacade)\n"
    )

    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action")
        == expected
    )


def test_alias_traversal_stops_at_an_already_visited_expression() -> None:
    expression = extract_node("alias")
    assert isinstance(expression, NodeNG)
    assert namespace.referenced(expression, {expression}) == set()
