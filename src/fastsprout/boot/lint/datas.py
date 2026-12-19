"""Check statically known DataS settings."""

import astroid.nodes as nodes
from astroid.exceptions import AstroidError
from astroid.objects import FrozenSet
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from fastsprout.actions.service.datas.types import DATAS_OPERATIONS

from .interface_decorators import inherits_datas

__all__ = ["DataSOptionsChecker"]

DATAS_CLASS = "fastsprout.actions.service.datas.implementation.service.DataS"
DATAS_OPTIONS = f"{DATAS_CLASS}.options"
REST_DATAS = "fastsprout.interfaces.rest.declaration.RestDeclaration.datas"


def datas_call(target: nodes.NodeNG) -> bool:
    inferred = safe_infer(target)
    if isinstance(inferred, nodes.FunctionDef):
        return inferred.qname() in {DATAS_OPTIONS, REST_DATAS}
    if not isinstance(inferred, nodes.ClassDef):
        return False
    try:
        return inferred.qname() == DATAS_CLASS or any(
            base.qname() == DATAS_CLASS for base in inferred.ancestors()
        )
    except AstroidError:
        return False


def invalid_chunk_size(value: nodes.NodeNG) -> bool:
    if isinstance(value, nodes.Const):
        result = value.value
        return result is not None and (
            isinstance(result, bool)
            or not isinstance(result, int)
            or result < 1
        )
    return isinstance(value, nodes.List | nodes.Tuple | nodes.Dict | nodes.Set)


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


class DataSOptionsChecker(BaseChecker):
    name = "fastsprout-datas-options"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9529": (
                "DataS chunk_size must be a positive integer or None",
                "invalid-datas-chunk-size",
                "Use a positive integer for DataS chunk_size.",
            ),
            "E9530": (
                "DataS operations must be a set of known operation names",
                "invalid-datas-operations",
                "Use a set or frozenset of DataS operation names.",
            ),
        }

    def visit_call(self, node: nodes.Call) -> None:
        for keyword in node.keywords:
            if (
                keyword.arg == "chunk_size"
                and isinstance(value := safe_infer(keyword.value), nodes.NodeNG)
                and invalid_chunk_size(value)
                and datas_call(node.func)
            ):
                self.add_message("invalid-datas-chunk-size", node=keyword.value)
            elif (
                keyword.arg == "operations"
                and invalid_operations(keyword.value, allow_none=True)
                and datas_call(node.func)
            ):
                self.add_message("invalid-datas-operations", node=keyword.value)

    def visit_assign(self, node: nodes.Assign) -> None:
        if any(
            isinstance(target, nodes.AssignName) and target.name == "operations"
            for target in node.targets
        ):
            self.check_class_operations(node.parent, node.value)

    def visit_annassign(self, node: nodes.AnnAssign) -> None:
        if (
            isinstance(node.target, nodes.AssignName)
            and node.target.name == "operations"
            and node.value is not None
        ):
            self.check_class_operations(node.parent, node.value)

    def check_class_operations(
        self, parent: nodes.NodeNG | None, value: nodes.NodeNG
    ) -> None:
        if (
            isinstance(parent, nodes.ClassDef)
            and invalid_operations(value, allow_none=False)
            and (datas_call(parent) or inherits_datas(parent))
        ):
            self.add_message("invalid-datas-operations", node=value)
