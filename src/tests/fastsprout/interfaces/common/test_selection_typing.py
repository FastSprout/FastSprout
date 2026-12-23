"""Type-check structural interface selections."""

from pathlib import Path

from tests.type_checking import TypeChecker


def test_selection_typing(type_checker: TypeChecker) -> None:
    source = Path(__file__).with_name("selection_typing.py.txt")
    type_checker.check(source)
