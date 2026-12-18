"""Diagnose interface declarations with no unique module owner."""

from pathlib import Path

import pytest
from astroid import extract_node
from astroid.nodes import Module as AstroidModule
from astroid.nodes import NodeNG

import fastsprout.boot.lint.namespace as namespace
import fastsprout.boot.lint.namespace_exposure as namespace_exposure
import fastsprout.boot.lint.namespace_imports as namespace_imports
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


def test_file_without_interface_declarations_has_no_ownership_error(
    package: Path,
) -> None:
    source = package / "catalog.py"
    source.write_text("class Catalog: pass\n")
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
            "class CatalogFacade(Facade): pass\n"
            "catalog = Module(facade=CatalogFacade)\n"
            "orders = Module.from_namespace(namespace=__name__)\n",
            [("ambiguous-module-action", 4)],
        ),
        (
            "catalog = Module.from_namespace('elsewhere')\n"
            "orders = Module.from_namespace(__name__)\n",
            [],
        ),
        (
            "catalog = Module.from_namespace('PACKAGE.catalog')\n"
            "orders = Module.from_namespace(__name__)\n",
            [("ambiguous-module-action", 4)],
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
        "async def stats() -> None: pass\n"
        + declarations.replace("PACKAGE", package.name)
    )

    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action")
        == expected
    )


@pytest.mark.parametrize("parent_module", [False, True])
@pytest.mark.parametrize("exposed", [False, True])
def test_parent_namespace_and_child_module_ownership(
    package: Path, parent_module: bool, exposed: bool
) -> None:
    if parent_module:
        (package / "__init__.py").write_text(
            "from fastsprout.modular import Module\n"
            "module = Module.from_namespace(__name__)\n"
        )
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
        "class CatalogFacade(Facade):\n"
        + ("    stats = stats\n" if exposed else "    pass\n")
        + "module = Module(CatalogFacade)\n"
    )

    expected = (
        [("ambiguous-module-action", 4)]
        if parent_module and not exposed
        else []
    )
    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action")
        == expected
    )


@pytest.mark.parametrize("complete", [False, True])
def test_custom_module_protocol_ownership(
    package: Path, complete: bool
) -> None:
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
        "class CatalogFacade(Facade): pass\n"
        "class OrdersFacade(Facade): pass\n"
        "class CustomModule:\n"
        "    settings = None\n"
        "    configure = None\n"
        "    @property\n"
        "    def facade(self): return OrdersFacade\n"
        + ("    def __help__(self): return ''\n" if complete else "")
        + "catalog = Module(CatalogFacade)\n"
        + "orders = CustomModule()\n"
    )

    expected = [("ambiguous-module-action", 4)] if complete else []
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
    assert namespace_exposure.referenced(expression, {expression}) == set()


def test_in_memory_module_has_no_parent_namespace() -> None:
    assert not namespace.ancestor_namespace(AstroidModule("example"))


def test_in_memory_modules_have_no_shared_project() -> None:
    assert not namespace_imports.same_project(
        AstroidModule("first"), AstroidModule("second")
    )


def test_invalid_parent_does_not_crash_child_lint(package: Path) -> None:
    (package / "__init__.py").write_text("class broken(:\n")
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
        "class CatalogFacade(Facade): pass\n"
        "module = Module(CatalogFacade)\n"
    )
    assert (
        lint(source, "--disable=all", "--enable=ambiguous-module-action") == []
    )
