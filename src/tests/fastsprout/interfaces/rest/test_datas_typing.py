"""Check the public DataS declaration with both supported type checkers."""

from pathlib import Path

from tests.type_checking import TypeChecker


def test_datas_typing(type_checker: TypeChecker) -> None:
    type_checker.check(Path(__file__).with_name("datas_typing.py.txt"))
