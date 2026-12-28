from pathlib import Path

from tests.type_checking import TypeChecker


def test_view_typing(type_checker: TypeChecker) -> None:
    type_checker.check(Path(__file__).with_name("view_typing.py.txt"))
