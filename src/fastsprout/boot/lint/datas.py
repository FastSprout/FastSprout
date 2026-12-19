"""Check statically known DataS settings."""

import astroid.nodes as nodes
from astroid.exceptions import AstroidError
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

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


class DataSOptionsChecker(BaseChecker):
    name = "fastsprout-datas-options"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9529": (
                "DataS chunk_size must be a positive integer or None",
                "invalid-datas-chunk-size",
                "Use a positive integer for DataS chunk_size.",
            )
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
