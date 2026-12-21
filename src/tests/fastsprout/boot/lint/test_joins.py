"""Check statically invalid DataS joins."""

from pathlib import Path

from tests.tools.test_pylint import lint


def test_invalid_static_joins(package: Path) -> None:
    source = package / "datas_joins.py"
    source.write_text(
        "from fastsprout.actions import DataS, Join\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class BookEntity: pass\n"
        "def join_factory(): pass\n"
        "DataS.options(joins='author')\n"
        "DataS.options(joins={1})\n"
        "DataS.options(joins={'author': 1})\n"
        "DataS.options(joins=join_factory)\n"
        "DataS.options(joins=[join_factory])\n"
        "DataS.options(joins=[Join])\n"
        "@rest.datas(BookEntity, joins=(None,))\n"
        "class BadService: pass\n"
        "class BooksService(DataS[BookEntity]):\n"
        "    joins = [42]\n"
        "class BadTypedService(DataS[BookEntity]):\n"
        "    joins: tuple = None\n"
        "class Other:\n"
        "    joins = [42]\n"
        "DataS.options(joins=None)\n"
        "DataS.options(joins=())\n"
        "def configure(dynamic):\n"
        "    DataS.options(joins=dynamic)\n"
        "    DataS.options(joins=(dynamic,))\n"
        "    DataS.options(joins=(dynamic, 42))\n"
        "class CustomJoin: pass\n"
        "DataS.options(joins=(Join(None, None, name='author'), CustomJoin()))\n"
    )

    messages = lint(source, "--disable=all", "--enable=invalid-datas-joins")

    assert messages == [
        ("invalid-datas-joins", line)
        for line in (5, 6, 7, 8, 9, 10, 11, 14, 16, 24)
    ]
