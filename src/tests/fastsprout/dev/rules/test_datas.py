"""Check invalid DataS sizes before a service starts."""

from collections.abc import Iterator
from pathlib import Path

import astroid
import astroid.nodes as nodes
import pytest
from astroid.exceptions import AstroidError

import fastsprout.dev.rules.datas as datas_lint
from tests.tools.test_pylint import lint


def test_invalid_static_chunk_sizes(package: Path) -> None:
    # given
    source = package / "datas_settings.py"
    source.write_text(
        "from fastsprout.actions import DataS as D\n"
        "class Other:\n"
        "    @staticmethod\n"
        "    def options(chunk_size): pass\n"
        "class Custom(D): pass\n"
        "class Bad(Bad): pass\n"
        "def callback(chunk_size): pass\n"
        "negative = -3\n"
        "D.options(chunk_size=0)\n"
        "D.options(chunk_size=negative)\n"
        "D.options(chunk_size=True)\n"
        "D.options(chunk_size=1.5)\n"
        "D.options(chunk_size='5')\n"
        "D.options(chunk_size=[])\n"
        "D(chunk_size=0)\n"
        "Custom.options(chunk_size=0)\n"
        "Custom(chunk_size=-1)\n"
        "D.options(chunk_size=1)\n"
        "D.options(chunk_size=None)\n"
        "D.options(operations=None)\n"
        "Other.options(chunk_size=0)\n"
        "Other.other(chunk_size=0)\n"
        "Bad(chunk_size=0)\n"
        "callback(chunk_size=0)\n"
        "def configure(size):\n"
        "    D.options(chunk_size=size)\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=invalid-datas-chunk-size"
    )

    # then
    assert messages == [
        ("invalid-datas-chunk-size", line) for line in range(9, 18)
    ]


def test_unresolvable_base_does_not_break_lint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    target = astroid.extract_node("class Broken: pass")
    assert isinstance(target, nodes.ClassDef)

    def broken_ancestors(owner: nodes.ClassDef) -> Iterator[nodes.ClassDef]:
        raise AstroidError("cannot inspect base")

    monkeypatch.setattr(nodes.ClassDef, "ancestors", broken_ancestors)

    # when
    result = datas_lint.datas_call(target)

    # then
    assert not result


def test_datas_decorator_and_options_alias(package: Path) -> None:
    # given
    source = package / "rest_datas_settings.py"
    source.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.rest import rest as api\n"
        "class BookEntity: pass\n"
        "options = DataS.options\n"
        "datas = api.datas\n"
        "options(chunk_size=0)\n"
        "@api.datas(BookEntity, chunk_size=-1)\n"
        "class BooksService: pass\n"
        "@datas(BookEntity, chunk_size=True)\n"
        "class OtherService: pass\n"
        "@api.datas(BookEntity, chunk_size=4)\n"
        "class ValidService: pass\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=invalid-datas-chunk-size"
    )

    # then
    assert messages == [
        ("invalid-datas-chunk-size", line) for line in (6, 7, 9)
    ]


def test_invalid_class_chunk_sizes(package: Path) -> None:
    # given
    source = package / "datas_class_chunk_size.py"
    source.write_text(
        "from fastsprout.actions import DataS\n"
        "class BookEntity: pass\n"
        "class Direct(DataS[BookEntity]):\n"
        "    chunk_size = 0\n"
        "class Inherited(Direct):\n"
        "    chunk_size: int = -1\n"
        "class Missing(DataS[BookEntity]):\n"
        "    chunk_size = None\n"
        "class Positive(DataS[BookEntity]):\n"
        "    chunk_size = 500\n"
        "class Other:\n"
        "    chunk_size = 0\n"
        "def configure(size):\n"
        "    class Dynamic(DataS[BookEntity]):\n"
        "        chunk_size = size\n"
        "DataS.options(chunk_size=frozenset())\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=invalid-datas-chunk-size"
    )

    # then
    assert messages == [
        ("invalid-datas-chunk-size", line) for line in (4, 6, 8, 16)
    ]


def test_invalid_static_operations(package: Path) -> None:
    # given
    source = package / "datas_operations.py"
    source.write_text(
        "from fastsprout.actions import DataS as D\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class BookEntity: pass\n"
        "class Custom(D): pass\n"
        "bad = {'get', 'unknown'}\n"
        "D.options(operations=bad)\n"
        "D.options(operations=frozenset({'delete', 'unknown'}))\n"
        "D(BookEntity, operations=['get'])\n"
        "Custom.options(operations={1})\n"
        "@rest.datas(BookEntity, operations={'unknown'})\n"
        "class InvalidService: pass\n"
        "class BadService(D[BookEntity]):\n"
        "    operations = {'bad'}\n"
        "class BadTypedService(D[BookEntity]):\n"
        "    operations: frozenset[str] = None\n"
        "class Other:\n"
        "    operations = {'bad'}\n"
        "D.options(operations=None)\n"
        "D.options(operations=set())\n"
        "D.options(operations=frozenset({'get', 'bulk_patch'}))\n"
        "def configure(dynamic):\n"
        "    D.options(operations=dynamic)\n"
        "    D.options(operations={dynamic, 'get'})\n"
        "    D.options(operations={dynamic, 'unknown'})\n"
        "D.options(operations='get')\n"
        "D.options(operations={'get': True})\n"
        "D.options(operations=('get',))\n"
        "class GoodService(D[BookEntity]):\n"
        "    operations: frozenset[str] = frozenset({'get'})\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=invalid-datas-operations"
    )

    # then
    assert messages == [
        ("invalid-datas-operations", line)
        for line in (6, 7, 8, 9, 10, 13, 15, 24, 25, 26, 27)
    ]


def test_invalid_static_dependencies(package: Path) -> None:
    # given
    source = package / "datas_dependencies.py"
    source.write_text(
        "from fastsprout.actions import DataS as D\n"
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class BookEntity: pass\n"
        "async def check(): pass\n"
        "bad = [check]\n"
        "D.options(dependencies=bad)\n"
        "D.options(dependencies=[None])\n"
        "D(BookEntity, dependencies={'bad'})\n"
        "@rest.datas(BookEntity, dependencies=[check])\n"
        "class InvalidService: pass\n"
        "class BadService(D[BookEntity]):\n"
        "    dependencies = [check]\n"
        "class BadTypedService(D[BookEntity]):\n"
        "    dependencies: tuple = None\n"
        "class Other:\n"
        "    dependencies = [check]\n"
        "D.options(dependencies=None)\n"
        "D.options(dependencies=[])\n"
        "D.options(dependencies=(Depends(check),))\n"
        "def configure(dynamic):\n"
        "    D.options(dependencies=dynamic)\n"
        "    D.options(dependencies=[dynamic, Depends(check)])\n"
        "    D.options(dependencies=[dynamic, check])\n"
        "D.options(dependencies='check')\n"
        "D.options(dependencies={'check': True})\n"
        "D.options(dependencies=[Depends])\n"
        "class GoodService(D[BookEntity]):\n"
        "    dependencies: tuple = (Depends(check),)\n"
        "from fastapi import Depends as NativeDepends\n"
        "D.options(dependencies=[NativeDepends(check)])\n"
        "D.options(dependencies=check)\n"
        "D.options(dependencies=Depends(check))\n"
        "D.options(dependencies=42)\n"
        "D.options(dependencies=NativeDepends(check))\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=invalid-datas-dependencies"
    )

    # then
    assert messages == [
        ("invalid-datas-dependencies", line)
        for line in (7, 8, 9, 10, 13, 15, 24, 25, 26, 27, 32, 33, 34, 35)
    ]


def test_invalid_static_page_schemas(package: Path) -> None:
    # given
    source = package / "datas_pages.py"
    source.write_text(
        "from fastsprout.actions import DataS as D, Page\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class BookEntity: pass\n"
        "class GoodPage(Page[BookEntity]): pass\n"
        "class BadPage: pass\n"
        "class ChildBadPage(BadPage): pass\n"
        "class UnknownPage(UnknownBase): pass\n"
        "def page_factory(): pass\n"
        "D.options(page=str)\n"
        "D.options(page=BadPage)\n"
        "D(BookEntity, page=ChildBadPage)\n"
        "@rest.datas(BookEntity, page=42)\n"
        "class InvalidService: pass\n"
        "class BadService(D[BookEntity]):\n"
        "    page_schema = BadPage\n"
        "class BadTypedService(D[BookEntity]):\n"
        "    page_schema: type = None\n"
        "class Other:\n"
        "    page_schema = BadPage\n"
        "D.options(page=None)\n"
        "D.options(page=Page[BookEntity])\n"
        "D.options(page=GoodPage)\n"
        "D.options(page=UnknownPage)\n"
        "D.options(page=page_factory)\n"
        "D.options(page=[])\n"
        "D.options(page=Page())\n"
        "def configure(dynamic):\n"
        "    D.options(page=dynamic)\n"
        "class GoodService(D[BookEntity]):\n"
        "    page_schema = GoodPage\n"
        "class Root: pass\n"
        "class Left(Root): pass\n"
        "class Right(Root): pass\n"
        "class Diamond(Left, Right): pass\n"
        "D.options(page=Diamond)\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=invalid-datas-page-schema"
    )

    # then
    assert messages == [
        ("invalid-datas-page-schema", line)
        for line in (9, 10, 11, 12, 15, 17, 24, 25, 26, 35)
    ]
