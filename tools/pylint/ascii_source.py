"""Require ASCII source text in Python files."""

from astroid.nodes import Module
from pylint.checkers import BaseRawFileChecker
from pylint.lint import PyLinter

__all__ = ["AsciiSourceChecker", "register"]


class AsciiSourceChecker(BaseRawFileChecker):
    name = "fastsprout-ascii-source"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs = {
            "C9511": (
                "Non-ASCII character in Python source",
                "non-ascii-source",
                "Use ASCII source text and escapes for Unicode data.",
            ),
        }

    def process_module(self, node: Module) -> None:
        with node.stream() as source:
            for number, line in enumerate(source, start=1):
                if not line.isascii():
                    column = next(
                        index for index, byte in enumerate(line) if byte >= 128
                    )
                    self.add_message(
                        "non-ascii-source", line=number, col_offset=column
                    )


def register(linter: PyLinter) -> None:
    linter.register_checker(AsciiSourceChecker(linter))
