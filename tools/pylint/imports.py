"""Enforce explicit imports from the allowed libraries."""

from typing import ClassVar

from astroid import nodes
from astroid.exceptions import TooManyLevelsError
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter

ALLOWED_MODULES = frozenset({"asyncio", "fastsprout", "typing"})
TYPING_MODULES = frozenset({"typing", "typing_extensions"})
IMPLEMENTATION_IMPORTS = {
    "fastsprout.core": frozenset({"pydantic", "pydantic_core"}),
    "fastsprout.core.fields": frozenset({"sqlalchemy"}),
    "fastsprout.data.backend.sql": frozenset(
        {"pydantic_core", "sqlalchemy", "sqlmodel"}
    ),
    "fastsprout.interfaces.rest": frozenset(
        {"anyio", "fastapi", "pydantic", "pydantic_core", "starlette"}
    ),
    "fastsprout.testing.interfaces": frozenset({"fastapi", "httpx"}),
}


def imported_modules(node: nodes.Import | nodes.ImportFrom) -> list[str]:
    if isinstance(node, nodes.Import):
        return [name for name, _ in node.names]
    try:
        return [node.root().relative_to_absolute_name(node.modname, node.level)]
    except TooManyLevelsError:
        return ["." * (node.level or 0) + node.modname]


def allowed_import(module: str, dependency: str) -> bool:
    return dependency in ALLOWED_MODULES or any(
        dependency in allowed
        and (module == owner or module.startswith(f"{owner}."))
        for owner, allowed in IMPLEMENTATION_IMPORTS.items()
    )


class ImportsChecker(BaseChecker):
    name = "fastsprout-imports"
    msgs: ClassVar[dict[str, tuple[str, str, str]]] = {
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

    def visit_import(self, node: nodes.Import | nodes.ImportFrom) -> None:
        if not isinstance(node.parent, nodes.Module):
            self.add_message("local-import", node=node)

        for module in imported_modules(node):
            if not allowed_import(node.root().name, module.partition(".")[0]):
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


def register(linter: PyLinter) -> None:
    linter.register_checker(ImportsChecker(linter))
