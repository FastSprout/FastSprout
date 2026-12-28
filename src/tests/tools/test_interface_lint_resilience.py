"""Check interface linting against ambiguous or incomplete source."""

from pathlib import Path
from typing import cast

import astroid
import pytest
from astroid.exceptions import AstroidError

import fastsprout.dev.rules.interface_decorators as interface_decorators
from fastsprout.dev.rules.interfaces import InterfaceOrderChecker

from .test_pylint import lint


def test_rest_datas_rejects_positional_entities(package: Path) -> None:
    # given
    path = package / "ordinary_base.py"
    path.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "class Ordinary: pass\n"
        "@rest.datas(BookEntity)\n"
        "class BooksService(Ordinary): pass\n"
    )

    # when
    diagnostics = lint(path, "--disable=all", "--enable=rest-datas-declaration")

    # then
    assert diagnostics == [("rest-datas-declaration", 4)]


def test_rest_datas_cannot_be_declared_twice(package: Path) -> None:
    # given
    path = package / "duplicate_datas.py"
    path.write_text(
        "from fastsprout.interfaces.rest import rest as api\n"
        "alias = api.datas\n"
        "@api.datas(operations={'get'})\n"
        "@alias(operations={'list'})\n"
        "class BooksService: pass\n"
    )

    # when
    diagnostics = lint(path, "--disable=all", "--enable=rest-datas-declaration")

    # then
    assert diagnostics == [("rest-datas-declaration", 5)]


def test_rest_datas_rejects_service_options(
    package: Path,
) -> None:
    # given
    path = package / "inherited_datas.py"
    path.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "class Defaults:\n"
        "    chunk_size = 4\n"
        "class Indirect(Defaults): pass\n"
        "@rest.datas(operations={'get'}, chunk_size=8)\n"
        "class BooksService(Indirect): pass\n"
        "@rest.datas(operations={'list'})\n"
        "class BaseService: pass\n"
        "@rest.datas(operations={'get'})\n"
        "class ChildService(BaseService): pass\n"
    )

    # when
    diagnostics = lint(path, "--disable=all", "--enable=rest-datas-declaration")

    # then
    assert diagnostics == [("rest-datas-declaration", 6)]


def test_rest_datas_checks_configured_decorator_aliases(package: Path) -> None:
    # given
    path = package / "configured_datas.py"
    path.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "configured = rest.datas(operations={'get'})\n"
        "alias = configured\n"
        "@alias\n"
        "class ConflictService:\n"
        "    chunk_size = 8\n"
        "@configured\n"
        "@configured\n"
        "class DuplicateService: pass\n"
        "@configured\n"
        "class ValidService: pass\n"
        "missing = rest.datas()\n"
        "@missing\n"
        "class MissingService: pass\n"
        "first = second\n"
        "second = first\n"
        "@first\n"
        "class UnknownService: pass\n"
        "for dynamic in ():\n"
        "    @dynamic\n"
        "    class DynamicService: pass\n"
    )

    # when
    diagnostics = lint(path, "--disable=all", "--enable=rest-datas-declaration")

    # then
    assert diagnostics == [
        ("rest-datas-declaration", 9),
        ("rest-datas-declaration", 14),
    ]


def test_unresolved_decorators_and_conflicting_bases_do_not_crash(
    package: Path,
) -> None:
    # given
    path = package / "unresolved.py"
    path.write_text(
        "from ....missing import rest\n"
        "from fastsprout.interfaces import unknown\n"
        "from fastsprout.interfaces.rest import rest as api\n"
        "@rest\n"
        "@unknown\n"
        "@factory().rest\n"
        "def action(): pass\n"
        "class A: pass\n"
        "class B: pass\n"
        "class AB(A, B): pass\n"
        "class BA(B, A): pass\n"
        "@api\n"
        "class ConflictService(AB, BA): pass\n"
    )

    # when
    diagnostics = lint(
        path, "--disable=all", "--enable=interface-decorator-order"
    )

    # then
    assert diagnostics == []


def test_inherited_service_methods_require_action_declarations(
    package: Path,
) -> None:
    # given
    path = package / "inherited_methods.py"
    path.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class Ordinary:\n"
        "    async def missing(self) -> int: return 1\n"
        "    @action\n"
        "    async def untyped(self): pass\n"
        "@rest\n"
        "class ItemsService(Ordinary): pass\n"
    )

    # when
    diagnostics = lint(
        path,
        "--disable=all",
        "--enable=missing-action-decorator,missing-action-result",
    )

    # then
    assert diagnostics == [
        ("missing-action-decorator", 8),
        ("missing-action-result", 8),
    ]


def test_unrelated_imports_and_recursive_aliases_are_ignored() -> None:
    # given
    module = astroid.parse(
        "from example import exposed\nimport example\nalias = exposed"
    )
    source, imported, assignment = module.body
    assert isinstance(source, astroid.nodes.ImportFrom)
    assert isinstance(imported, astroid.nodes.Import)
    assert isinstance(assignment, astroid.nodes.Assign)
    source = cast(astroid.nodes.ImportFrom, source)
    imported = cast(astroid.nodes.Import, imported)
    assignment = cast(astroid.nodes.Assign, assignment)
    alias = assignment.targets[0]
    assert isinstance(alias, astroid.nodes.AssignName)
    alias = cast(astroid.nodes.AssignName, alias)

    # when
    foreign_from = interface_decorators.import_from_path("other", source)
    foreign_import = interface_decorators.import_path("other", imported)
    recursive = interface_decorators.assigned_path(alias, {id(alias)})
    non_symbol = interface_decorators.imported_symbol(
        source, "example", "exposed"
    )

    # then
    assert foreign_from == ((), False)
    assert foreign_import == ()
    assert recursive == ((), False)
    assert not non_symbol


def test_decorated_service_is_recognized_when_ancestors_cannot_be_inferred(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    module = astroid.parse(
        "from fastsprout.interfaces.rest import rest\n"
        "@rest\n"
        "class PricesService: pass\n"
    )
    service = module.body[-1]
    assert isinstance(service, astroid.nodes.ClassDef)
    service = cast(astroid.nodes.ClassDef, service)

    def broken_ancestors() -> None:
        raise AstroidError("cannot infer ancestors")

    monkeypatch.setattr(service, "ancestors", broken_ancestors)

    # when
    recognized = InterfaceOrderChecker.is_service(service)

    # then
    assert recognized


def test_only_service_options_allow_implicit_operations(package: Path) -> None:
    path = package / "operations.py"
    path.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.cli import cli\n"
        "DataS.options(operations=None)\n"
        "cli.datas(operations=None)\n"
    )
    assert lint(path, "--disable=all", "--enable=invalid-datas-operations") == [
        ("invalid-datas-operations", 4)
    ]
