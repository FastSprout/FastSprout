"""Check the DataF contract with both supported type checkers."""

from pathlib import Path

from tests.type_checking import TypeChecker


def test_dataf_types(type_checker: TypeChecker) -> None:
    type_checker.check(Path(__file__).with_name("dataf_typing.py.txt"))
