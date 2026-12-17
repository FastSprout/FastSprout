from pathlib import Path

from tests.type_checking import TypeChecker


def test_sync_typing(type_checker: TypeChecker) -> None:
    # given
    source = Path(__file__).with_name("sync_typing.py.txt")

    # then
    type_checker.check(source)
