"""Accepted and rejected public contracts use the repository type checkers."""

from pathlib import Path

from tests.type_checking import TypeChecker


class TestModularTyping:
    def test_public_contracts(self, type_checker: TypeChecker) -> None:
        # given
        source = Path(__file__).with_name("typing.py.txt")

        # then
        type_checker.check(source)

    def test_generic_activation(self, type_checker: TypeChecker) -> None:
        # given
        source = Path(__file__).with_name("typing_activation.py.txt")

        # then
        type_checker.check(source)
