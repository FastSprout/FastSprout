"""Type-check REST actions with ordinary Python receiver names."""

from pathlib import Path

from tests.type_checking import TypeChecker


def test_receiver_action_typing(type_checker: TypeChecker) -> None:
    type_checker.check(
        Path(__file__).with_name("receiver_action_typing.py.txt")
    )
