"""Reject private names and require explicit Python packages."""

from pathlib import Path

import astroid.nodes as nodes
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter

__all__ = ["NamesChecker", "inferred_bases", "register"]

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CLASS_SUFFIXES = {
    "typing.Protocol": ("able", "protocol-name"),
    "typing_extensions.Protocol": ("able", "protocol-name"),
    "fastsprout.core.schema.BaseSchema": ("Schema", "schema-class-name"),
}
ENTITY_BASE = "fastsprout.data.entity.Entitieable"
DTO_BASE = "fastsprout.core.dto.base.DTO"


def inferred_bases(node: nodes.ClassDef) -> set[nodes.ClassDef]:
    return {
        target
        for base in node.bases
        if isinstance(
            target := safe_infer(
                base.value if isinstance(base, nodes.Subscript) else base
            ),
            nodes.ClassDef,
        )
    }


def is_entity(bases: set[nodes.ClassDef]) -> bool:
    seen: set[nodes.ClassDef] = set()
    entity = False
    while bases:
        base = bases.pop()
        name = base.qname()
        if name == DTO_BASE:
            return False
        entity |= name == ENTITY_BASE
        seen.add(base)
        bases.update(inferred_bases(base) - seen)
    return entity


class NamesChecker(BaseChecker):
    name = "fastsprout-names"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs = {
            "C9525": (
                "Entity class %r must have a name ending in Entity",
                "entity-class-name",
                "Use the Entity suffix on FastSprout entity subclasses.",
            ),
            "C9524": (
                "Schema class %r must have a name ending in Schema",
                "schema-class-name",
                "Use the Schema suffix on classes declared with BaseSchema.",
            ),
            "C9523": (
                "Protocol %r must end in able",
                "protocol-name",
                "Name protocol classes with the able suffix.",
            ),
            "C9504": (
                "%s name %r must not start with an underscore",
                "private-name",
                "Use public names; discard variables and Python dunders are allowed.",
            ),
            "C9505": (
                "Python filename %r must not start with an underscore",
                "private-module-name",
                "Only __init__.py may start with an underscore.",
            ),
            "C9506": (
                "Directory %s must contain __init__.py",
                "missing-package-init",
                "Every directory containing Python files, except the repository root, must be a package.",
            ),
        }
        self.reported_packages: set[Path] = set()

    def open(self) -> None:
        self.reported_packages.clear()

    def check_name(self, node: nodes.NodeNG, name: str, kind: str) -> None:
        if not name.startswith("_") or (
            name == "_" and kind in {"Variable", "Import"}
        ):
            return
        if (
            kind != "Class"
            and len(name) > 4
            and name.startswith("__")
            and name.endswith("__")
        ):
            return
        self.add_message("private-name", node=node, args=(kind, name))

    def visit_module(self, node: nodes.Module) -> None:
        if node.file is None:
            return
        path = Path(node.file).resolve()
        if path.name.startswith("_") and path.name != "__init__.py":
            self.add_message(
                "private-module-name", node=node, line=1, args=(path.name,)
            )
        self.check_package(node, path.parent)

    def check_package(self, node: nodes.Module, directory: Path) -> None:
        if directory == PROJECT_ROOT or directory in self.reported_packages:
            return
        if not (directory / "__init__.py").is_file():
            self.reported_packages.add(directory)
            self.add_message(
                "missing-package-init",
                node=node,
                line=1,
                args=(str(directory),),
            )

    def visit_classdef(self, node: nodes.ClassDef) -> None:
        self.check_name(node, node.name, "Class")
        bases = inferred_bases(node)
        entity = is_entity(bases.copy())
        for base in bases:
            if rule := CLASS_SUFFIXES.get(base.qname()):
                suffix, message = rule
                if not (
                    node.name.endswith(suffix)
                    or (entity and suffix == "Schema")
                ):
                    self.add_message(message, node=node, args=(node.name,))
        if entity and not node.name.endswith("Entity"):
            self.add_message("entity-class-name", node=node, args=(node.name,))

    def visit_functiondef(self, node: nodes.FunctionDef) -> None:
        self.check_name(node, node.name, "Function")

    visit_asyncfunctiondef = visit_functiondef

    def visit_assignname(self, node: nodes.AssignName) -> None:
        self.check_name(node, node.name, "Variable")

    def visit_assignattr(self, node: nodes.AssignAttr) -> None:
        self.check_name(node, node.attrname, "Attribute")

    def visit_import(self, node: nodes.Import) -> None:
        for name, alias in node.names:
            self.check_name(node, alias or name.split(".")[0], "Import")

    def visit_importfrom(self, node: nodes.ImportFrom) -> None:
        for name, alias in node.names:
            self.check_name(node, alias or name, "Import")


def register(linter: PyLinter) -> None:
    linter.register_checker(NamesChecker(linter))
