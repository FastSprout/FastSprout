from pathlib import Path

from tests.type_checking import TypeChecker


def test_generator_typing(type_checker: TypeChecker) -> None:
    source = Path(__file__).with_name("generator_typing.py.txt")
    type_checker.check(source)
