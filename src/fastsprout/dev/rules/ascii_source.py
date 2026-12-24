"""Require ASCII source text in Python files."""

import astroid.nodes as nodes
from pylint.checkers import BaseRawFileChecker
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

__all__ = ["AsciiSourceChecker"]


class AsciiSourceChecker(BaseRawFileChecker):
    name = "fastsprout-ascii-source"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "C9511": (
                "Non-ASCII character in Python source",
                "non-ascii-source",
                "Use ASCII source text and escapes for Unicode data.",
            ),
        }

    def process_module(self, node: nodes.Module) -> None:
        source = node.stream()
        if source is None:
            return
        with source:
            for number, line in enumerate(source, start=1):
                if not line.isascii():
                    column = next(
                        index for index, byte in enumerate(line) if byte >= 128
                    )
                    self.add_message(
                        "non-ascii-source", line=number, col_offset=column
                    )
