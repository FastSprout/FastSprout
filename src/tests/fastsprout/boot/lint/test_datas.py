"""Check invalid DataS sizes before a service starts."""

from collections.abc import Iterator
from pathlib import Path

import astroid
import astroid.nodes as nodes
import pytest
from astroid.exceptions import AstroidError

import fastsprout.boot.lint.datas as datas_lint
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
