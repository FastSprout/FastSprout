"""Check statically known DataS settings."""

import astroid.nodes as nodes
from astroid.bases import Instance
from astroid.exceptions import AstroidError
from astroid.objects import FrozenSet
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from fastsprout.actions.service.datas.schemas import SCHEMA_OPERATIONS
from fastsprout.actions.service.datas.types import DATAS_OPERATIONS

from .datas_schemas import (
    class_or_unknown,
    invalid_filter_schema,
    invalid_schema,
)
from .interface_decorators import decorator_path, inherits_datas, interface_name
from .rest_selection import is_selection

__all__ = ["DataSOptionsChecker"]

DATAS_CLASS = "fastsprout.actions.service.datas.implementation.service.DataS"
DATAS_OPTIONS = f"{DATAS_CLASS}.options"
INTERFACE_DATAS = "fastsprout.interfaces.common.datas.DataSInterface.datas"
PAGE_CLASS = "fastsprout.actions.service.datas.types.Page"
CLASS_SCHEMAS = set(SCHEMA_OPERATIONS)
SCHEMA_OPTIONS = {name.removesuffix("_schema") for name in CLASS_SCHEMAS}
DEPENDENCY_MARKERS = {
    "fastsprout.core.depends.marker.DependsClass",
    "fastsprout.core.depends.marker.FastSproutDepends",
    "fastapi.params.Depends",
    "fastapi.params.Security",
}


def datas_call(target: nodes.NodeNG) -> bool:
    path, reexport = decorator_path(target)
    if path[-1:] == ("datas",) and interface_name(path, reexport) is not None:
        return True
    inferred = safe_infer(target)
    if isinstance(inferred, nodes.FunctionDef):
        return inferred.qname() in {DATAS_OPTIONS, INTERFACE_DATAS}
    if not isinstance(inferred, nodes.ClassDef):
        return False
    try:
        return inferred.qname() == DATAS_CLASS or any(
            base.qname() == DATAS_CLASS for base in inferred.ancestors()
        )
    except AstroidError:
        return False


def invalid_chunk_size(value: nodes.NodeNG, *, allow_none: bool) -> bool:
    inferred = safe_infer(value)
    if isinstance(inferred, nodes.Const):
        result = inferred.value
        return (result is None and not allow_none) or (
            result is not None
            and (
                isinstance(result, bool)
                or not isinstance(result, int)
                or result < 1
            )
        )
    return isinstance(
        inferred, nodes.List | nodes.Tuple | nodes.Dict | nodes.Set | FrozenSet
    )


def invalid_operations(value: nodes.NodeNG, *, allow_none: bool) -> bool:
    inferred = safe_infer(value)
    if isinstance(inferred, nodes.Const):
        return inferred.value is not None or not allow_none
    if isinstance(inferred, nodes.List | nodes.Tuple | nodes.Dict):
        return True
    if not isinstance(inferred, nodes.Set | FrozenSet):
        return False
    return any(
        invalid_operation(item)
        for item in inferred.elts
        if isinstance(item, nodes.NodeNG)
    )


def invalid_operation(value: nodes.NodeNG) -> bool:
    resolved = safe_infer(value)
    return isinstance(resolved, nodes.Const) and (
        not isinstance(resolved.value, str)
        or resolved.value not in DATAS_OPERATIONS
    )


def invalid_dependencies(value: nodes.NodeNG, *, allow_none: bool) -> bool:
    inferred = safe_infer(value)
    if isinstance(inferred, nodes.Const):
        return inferred.value is not None or not allow_none
    if isinstance(inferred, nodes.FunctionDef | nodes.ClassDef | nodes.Lambda):
        return True
    if isinstance(inferred, nodes.Set | FrozenSet | nodes.Dict):
        return True
    if isinstance(inferred, nodes.List | nodes.Tuple):
        return any(
            invalid_dependency(item)
            for item in inferred.elts
            if isinstance(item, nodes.NodeNG)
        )
    return (
        isinstance(inferred, Instance)
        and inferred.qname() in DEPENDENCY_MARKERS
    )


def invalid_dependency(value: nodes.NodeNG) -> bool:
    return isinstance(
        safe_infer(value),
        nodes.Const
        | nodes.FunctionDef
        | nodes.ClassDef
        | nodes.Lambda
        | nodes.List
        | nodes.Tuple
        | nodes.Dict
        | nodes.Set
        | FrozenSet,
    )


def invalid_joins(value: nodes.NodeNG, *, allow_none: bool) -> bool:
    inferred = safe_infer(value)
    if isinstance(inferred, nodes.Const):
        return inferred.value is not None or not allow_none
    if isinstance(inferred, nodes.List | nodes.Tuple):
        return any(
            invalid_dependency(item)
            for item in inferred.elts
            if isinstance(item, nodes.NodeNG)
        )
    return isinstance(
        inferred,
        nodes.Set
        | FrozenSet
        | nodes.Dict
        | nodes.ClassDef
        | nodes.FunctionDef
        | nodes.Lambda,
    )


def invalid_page(value: nodes.NodeNG, *, allow_none: bool) -> bool:
    inferred = safe_infer(value)
    if isinstance(inferred, nodes.Const):
        return inferred.value is not None or not allow_none
    if isinstance(inferred, nodes.ClassDef):
        return not class_or_unknown(inferred, {PAGE_CLASS})
    return isinstance(inferred, Instance | nodes.FunctionDef | nodes.Lambda)


CLASS_OPTION_VALIDATORS = {
    "chunk_size": invalid_chunk_size,
    "operations": invalid_operations,
    "dependencies": invalid_dependencies,
    "joins": invalid_joins,
    "page_schema": invalid_page,
    "filter_schema": invalid_filter_schema,
    **dict.fromkeys(CLASS_SCHEMAS, invalid_schema),
}
CALL_OPTION_VALIDATORS = {
    "chunk_size": invalid_chunk_size,
    "operations": invalid_operations,
    "dependencies": invalid_dependencies,
    "joins": invalid_joins,
    "page": invalid_page,
    **dict.fromkeys(SCHEMA_OPTIONS | CLASS_SCHEMAS, invalid_schema),
}


class DataSOptionsChecker(BaseChecker):
    name = "fastsprout-datas-options"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9529": (
                "DataS chunk_size must be positive; None is allowed only as an argument",
                "invalid-datas-chunk-size",
                "Use a positive integer, or None as a configuration argument.",
            ),
            "E9530": (
                "DataS operations must be a set of known operation names",
                "invalid-datas-operations",
                "Use a set or frozenset of DataS operation names.",
            ),
            "E9531": (
                "DataS dependencies must be a sequence of Depends markers",
                "invalid-datas-dependencies",
                "Wrap DataS dependencies in Depends and pass them in a sequence.",
            ),
            "E9532": (
                "DataS page must be a Page subclass",
                "invalid-datas-page-schema",
                "Use a Page subclass or None as a configuration argument.",
            ),
            "E9533": (
                "DataS joins must be a sequence of Joinable objects",
                "invalid-datas-joins",
                "Pass a sequence of join declarations.",
            ),
            "E9546": (
                "DataS filter_schema must be a BaseSchema subclass or None",
                "invalid-datas-filter-schema",
                "Assign the filter schema class, not an instance.",
            ),
            "E9534": (
                "DataS schema must be a FastSprout schema or entity type",
                "invalid-datas-schema",
                "Use a FastSprout schema, entity, or None.",
            ),
        }

    def visit_call(self, node: nodes.Call) -> None:
        for keyword in node.keywords:
            if (
                keyword.arg in CALL_OPTION_VALIDATORS
                and CALL_OPTION_VALIDATORS[keyword.arg](
                    keyword.value,
                    allow_none=keyword.arg != "operations"
                    or not is_selection(node),
                )
                and datas_call(node.func)
            ):
                name = keyword.arg
                if name in SCHEMA_OPTIONS | CLASS_SCHEMAS:
                    name = "schema"
                elif name == "page":
                    name = "page_schema"
                self.add_message(
                    f"invalid-datas-{name.replace('_', '-')}",
                    node=keyword.value,
                )

    def visit_assign(self, node: nodes.Assign) -> None:
        for target in node.targets:
            if (
                isinstance(target, nodes.AssignName)
                and target.name in CLASS_OPTION_VALIDATORS
            ):
                self.check_class_option(node.parent, target.name, node.value)

    def visit_annassign(self, node: nodes.AnnAssign) -> None:
        if (
            isinstance(node.target, nodes.AssignName)
            and node.target.name in CLASS_OPTION_VALIDATORS
            and node.value is not None
        ):
            self.check_class_option(node.parent, node.target.name, node.value)

    def check_class_option(
        self, parent: nodes.NodeNG | None, name: str, value: nodes.NodeNG
    ) -> None:
        if (
            isinstance(parent, nodes.ClassDef)
            and name in CLASS_OPTION_VALIDATORS
            and CLASS_OPTION_VALIDATORS[name](
                value,
                allow_none=name in CLASS_SCHEMAS or name == "filter_schema",
            )
            and (datas_call(parent) or inherits_datas(parent))
        ):
            self.add_message(
                "invalid-datas-schema"
                if name in CLASS_SCHEMAS
                else f"invalid-datas-{name.replace('_', '-')}",
                node=value,
            )
