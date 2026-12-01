"""Verify Boot and its composition contracts with both type checkers."""

from pathlib import Path

from tests.type_checking import TypeChecker


def test_typing(type_checker: TypeChecker) -> None:
    # given
    source = Path(__file__).with_name("composition_typing.py.txt")

    # then
    type_checker.check(source)
