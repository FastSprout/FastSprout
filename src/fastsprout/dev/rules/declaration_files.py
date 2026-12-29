"""Check that related declarations have their own files."""

from pathlib import Path

import astroid.nodes as nodes
from astroid.bases import UnionType
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .consts import ENTITY_BASE, NON_SCHEMA_BASES
from .interface_decorators import imported_symbol, inferred_bases
from .names import inherited_base_names

__all__ = ["DeclarationFilesChecker"]


def qualified_name(node: nodes.NodeNG) -> str:
    result = safe_infer(node)
    if isinstance(result, (nodes.ClassDef, nodes.FunctionDef)):
        return result.qname()
    return ""


def type_declaration(node: nodes.Assign | nodes.AnnAssign) -> bool:
    if isinstance(node, nodes.AnnAssign):
        return qualified_name(node.annotation) in {
            "typing.TypeAlias",
            "typing_extensions.TypeAlias",
        }
    if isinstance(node.value, nodes.Call):
        name = qualified_name(node.value.func)
        return any(
            name == f"{module}.{symbol}"
            or imported_symbol(node.value.func, module, symbol)
            for module in ("typing", "typing_extensions")
            for symbol in (
                "TypeVar",
                "ParamSpec",
                "TypeVarTuple",
                "NewType",
                "NamedTuple",
                "TypedDict",
                "TypeAliasType",
            )
        )
    return isinstance(safe_infer(node.value), (nodes.ClassDef, UnionType))


def final_declaration(node: nodes.Assign | nodes.AnnAssign) -> bool:
    if not isinstance(node, nodes.AnnAssign):
        return False
    return any(
        qualified_name(name) in {"typing.Final", "typing_extensions.Final"}
        for name in node.annotation.nodes_of_class(
            (nodes.Name, nodes.Attribute)
        )
    )


class DeclarationFilesChecker(BaseChecker):
    name = "fastsprout-declaration-files"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "C9528": (
                "Constant %r belongs in consts.py or *_consts.py",
                "constant-file",
                "Group constants in dedicated files.",
            ),
            "C9529": (
                "Type %r belongs in types.py or *_type.py",
                "type-file",
                "Group types in dedicated files.",
            ),
            "C9530": (
                "Schema %r belongs in schemas.py or *_schemas.py",
                "schema-file",
                "Group schemas in dedicated files.",
            ),
            "C9531": (
                "Entity %r belongs in entities.py or *_entities.py",
                "entity-file",
                "Group entities in dedicated files.",
            ),
            "C9532": (
                "Service %r belongs in a service file",
                "service-file",
                "Group services in dedicated files.",
            ),
        }

    def check_file(
        self,
        node: nodes.NodeNG,
        name: str,
        message: str,
        names: tuple[str, ...],
    ) -> None:
        stem = Path(node.root().file or "").stem
        if not any(
            stem.endswith(item[1:]) if item.startswith("*") else stem == item
            for item in names
        ):
            self.add_message(message, node=node, args=(name,))

    def check_assignment(
        self, node: nodes.Assign | nodes.AnnAssign, target: nodes.NodeNG
    ) -> None:
        if not isinstance(target, nodes.AssignName):
            return
        scope = node.scope()
        if isinstance(
            scope, nodes.ClassDef
        ) and "enum.Enum" in inherited_base_names(inferred_bases(scope)):
            return
        if type_declaration(node) and (
            isinstance(node, nodes.AnnAssign)
            or isinstance(node.value, nodes.Call)
            or target.name[:1].isupper()
        ):
            self.check_file(node, target.name, "type-file", ("types", "*_type"))
        elif final_declaration(node) or (
            target.name.isupper() and not target.name.startswith("__")
        ):
            self.check_file(
                node, target.name, "constant-file", ("consts", "*_consts")
            )

    def visit_assign(self, node: nodes.Assign) -> None:
        for target in node.targets:
            for name in target.nodes_of_class(nodes.AssignName):
                self.check_assignment(node, name)

    def visit_annassign(self, node: nodes.AnnAssign) -> None:
        self.check_assignment(node, node.target)

    def visit_typealias(self, node: nodes.TypeAlias) -> None:
        self.check_file(node, node.name.name, "type-file", ("types", "*_type"))

    def visit_classdef(self, node: nodes.ClassDef) -> None:
        if node.qname() in NON_SCHEMA_BASES:
            return
        ancestors = inherited_base_names(inferred_bases(node))
        if ENTITY_BASE in ancestors and ancestors.isdisjoint(NON_SCHEMA_BASES):
            self.check_file(
                node, node.name, "entity-file", ("entities", "*_entities")
            )
        elif (
            "fastsprout.core.types.schema.Schema" in ancestors
            and ancestors.isdisjoint(NON_SCHEMA_BASES)
        ):
            self.check_file(
                node, node.name, "schema-file", ("schemas", "*_schemas")
            )
        elif node.name.endswith("Service"):
            self.check_file(
                node,
                node.name,
                "service-file",
                ("service", "*_service", "services", "*_services"),
            )
