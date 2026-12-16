"""Enforce explicit imports from the allowed libraries."""

from typing import ClassVar

from astroid import nodes
from astroid.exceptions import TooManyLevelsError
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter

ALLOWED_MODULES = frozenset({"asyncio", "fastsprout", "typing"})


def imported_modules(node: nodes.Import | nodes.ImportFrom) -> list[str]:
    if isinstance(node, nodes.Import):
        return [name for name, _ in node.names]
    try:
        return [node.root().relative_to_absolute_name(node.modname, node.level)]
    except TooManyLevelsError:
        return ["." * (node.level or 0) + node.modname]


class ImportsChecker(BaseChecker):
    name = "fastsprout-imports"
    msgs: ClassVar[dict[str, tuple[str, str, str]]] = {
        "E9520": (
            "Import %r is disallowed; use asyncio, typing, or fastsprout",
            "disallowed-import",
            "Use asyncio, typing, fastsprout, or their submodules.",
        ),
        "C9521": (
            "Move the import to module level",
            "local-import",
            "Keep imports at module level.",
        ),
        "C9522": (
            "Use a module-level import instead of a dynamic import",
            "lazy-import",
            "Use explicit imports.",
        ),
    }

    def visit_import(self, node: nodes.Import | nodes.ImportFrom) -> None:
        if not isinstance(node.parent, nodes.Module):
            self.add_message("local-import", node=node)

        for module in imported_modules(node):
            if module.partition(".")[0] not in ALLOWED_MODULES:
                self.add_message("disallowed-import", node=node, args=(module,))

    visit_importfrom = visit_import

    def visit_call(self, node: nodes.Call) -> None:
        target = safe_infer(node.func)
        if target is not None and getattr(target, "qname", lambda: "")() in {
            "builtins.__import__",
            "importlib.import_module",
            "importlib.util.LazyLoader",
        }:
            self.add_message("lazy-import", node=node)


def register(linter: PyLinter) -> None:
    linter.register_checker(ImportsChecker(linter))
