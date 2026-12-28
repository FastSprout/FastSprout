"""Enforce explicit imports from the allowed libraries."""

from pathlib import Path
from sys import stdlib_module_names

import astroid.nodes as nodes
from astroid.exceptions import TooManyLevelsError
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.checkers.utils import in_type_checking_block
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .consts import ALLOWED_MODULES, IMPLEMENTATION_IMPORTS, TYPING_MODULES
from .modular import module_contract_entries

__all__ = ["ImportsChecker", "allowed_import"]


def imported_modules(node: nodes.Import | nodes.ImportFrom) -> list[str]:
    if isinstance(node, nodes.Import):
        return [name for name, _ in node.names]
    try:
        return [
            node.root().relative_to_absolute_name(
                node.modname or "", node.level
            )
        ]
    except TooManyLevelsError:
        return ["." * (node.level or 0) + (node.modname or "")]


def allowed_import(module: str, dependency: str) -> bool:
    if module.partition(".")[0] in {"fastsprout", "tests", "tools"} and (
        dependency in stdlib_module_names
        or dependency == "annotationlib"  # Standard library since Python 3.14.
    ):
        return True
    return dependency in ALLOWED_MODULES or any(
        dependency in allowed
        and any(
            name == owner or name.startswith(f"{owner}.")
            for name in (module, module.removeprefix("tests."))
        )
        for owner, allowed in IMPLEMENTATION_IMPORTS.items()
    )


def is_project_module(directory: Path, name: str) -> bool:
    project = next(
        (
            parent
            for parent in (directory, *directory.parents)
            if (parent / "pyproject.toml").is_file()
        ),
        None,
    )
    if project is None:
        return False
    for root in (project, project / "src"):
        candidate = root.joinpath(*name.split("."))
        if (
            candidate.with_suffix(".py").is_file()
            or (candidate / "__init__.py").is_file()
        ):
            return True
    return False


def is_local_module(node: nodes.Import | nodes.ImportFrom, name: str) -> bool:
    filename = node.root().file
    if filename is None:
        return False
    directory = Path(filename).parent
    if isinstance(node, nodes.ImportFrom) and node.level:
        for _ in range(node.level):
            if not (directory / "__init__.py").is_file():
                return False
            directory = directory.parent
        return True
    sibling = directory.joinpath(*name.split("."))
    return (
        sibling.with_suffix(".py").is_file()
        or (sibling / "__init__.py").is_file()
        or is_project_module(directory, name)
    )


class ImportsChecker(BaseChecker):
    name = "fastsprout-imports"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.module_roots: set[str] | None = None
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9520": (
                "Import %r is disallowed in this module",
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
            "E9526": (
                "Use a concrete type instead of Any",
                "explicit-any",
                "Disallow Any from typing and typing_extensions.",
            ),
        }

    def open(self) -> None:
        self.module_roots = None

    def is_module_dependency(self, name: str) -> bool:
        if self.module_roots is None:
            self.module_roots = {
                entry.value.partition(":")[0].partition(".")[0]
                for entry in module_contract_entries()
            }
        return name.partition(".")[0] in self.module_roots

    def visit_import(self, node: nodes.Import | nodes.ImportFrom) -> None:
        parent = node.parent
        if not isinstance(parent, nodes.Module) and not (
            isinstance(parent, nodes.If)
            and isinstance(parent.parent, nodes.Module)
            and node in parent.body
            and in_type_checking_block(node)
        ):
            self.add_message("local-import", node=node)

        if not self.linter.is_message_enabled("disallowed-import"):
            return
        for module in imported_modules(node):
            root = node.root()
            if not (
                allowed_import(root.name, module.partition(".")[0])
                or is_local_module(node, module)
                or self.is_module_dependency(module)
            ):
                self.add_message("disallowed-import", node=node, args=(module,))

    def visit_importfrom(self, node: nodes.ImportFrom) -> None:
        self.visit_import(node)
        if (
            not node.level
            and node.modname in TYPING_MODULES
            and any(name == "Any" for name, _ in node.names)
        ):
            self.add_message("explicit-any", node=node)

    def visit_attribute(self, node: nodes.Attribute) -> None:
        if node.attrname != "Any":
            return
        if isinstance(node.parent, nodes.Compare) and all(
            operator in {"is", "is not"} for operator, _ in node.parent.ops
        ):
            return
        module = safe_infer(node.expr)
        if isinstance(module, nodes.Module) and module.name in TYPING_MODULES:
            self.add_message("explicit-any", node=node)

    def visit_call(self, node: nodes.Call) -> None:
        target = safe_infer(node.func)
        if target is not None and getattr(target, "qname", lambda: "")() in {
            "builtins.__import__",
            "importlib.import_module",
            "importlib.util.LazyLoader",
        }:
            self.add_message("lazy-import", node=node)
