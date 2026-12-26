"""Identify related modules that should share a package."""

from pathlib import Path

import astroid.nodes as nodes
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .consts import MIN_RELATED_MODULES

__all__ = ["FileGroupsChecker"]


def prefix(path: Path) -> str:
    name = path.stem.removeprefix("base_test_").removeprefix("test_")
    group, separator, _ = name.partition("_")
    return group if separator else ""


class FileGroupsChecker(BaseChecker):
    name = "fastsprout-file-groups"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "C9527": (
                "Related modules share the prefix %r; group them in a package",
                "related-file-prefix",
                "Keep related modules together instead of repeating their prefix.",
            )
        }

    def visit_module(self, node: nodes.Module) -> None:
        if node.file is None:
            return
        path = Path(node.file)
        group = prefix(path)
        if not group:
            return
        related = sum(
            prefix(sibling) == group for sibling in path.parent.glob("*.py")
        )
        if related >= MIN_RELATED_MODULES:
            self.add_message(
                "related-file-prefix", node=node, line=1, args=(group,)
            )
