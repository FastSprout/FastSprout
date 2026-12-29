"""Require framework exceptions to inherit from FastSproutError."""

from pathlib import Path

import astroid.nodes as nodes
from astroid.bases import Instance
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

__all__ = ["ExceptionsChecker"]

SOURCE = Path(__file__).resolve().parents[2]
BASE = "fastsprout.core.exceptions.FastSproutError"


class ExceptionsChecker(BaseChecker):
    name = "fastsprout-exceptions"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9507": (
                "Raised exception must inherit from FastSproutError",
                "non-fastsprout-exception",
                "Framework exceptions must inherit from FastSproutError.",
            ),
        }

    def visit_raise(self, node: nodes.Raise) -> None:
        path = node.root().file
        if (
            node.exc is None
            or path is None
            or not Path(path).resolve().is_relative_to(SOURCE)
        ):
            return
        inferred = safe_infer(node.exc)
        if isinstance(inferred, Instance):
            inferred = inferred._proxied
        if isinstance(inferred, nodes.ClassDef) and not any(
            cls.qname() == BASE for cls in (inferred, *inferred.ancestors())
        ):
            self.add_message("non-fastsprout-exception", node=node)
