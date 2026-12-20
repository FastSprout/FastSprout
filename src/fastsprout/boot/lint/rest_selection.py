"""Check where REST DataS operation selections are applied."""

import astroid.nodes as nodes
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .interface_decorators import (
    configured_decorator,
    decorator_path,
    inferred_bases,
    inherited_bases,
    inherits_datas,
    interface_name,
)

__all__ = [
    "RestSelectionTargetChecker",
    "datas_declaration",
    "rest_selection_value",
]


def datas_declaration(decorators: list[nodes.NodeNG]) -> nodes.Call | None:
    for decorator in decorators:
        call = configured_decorator(decorator)
        if call is not None:
            path, reexport = decorator_path(call)
            if interface_name(path, reexport) == "rest" and path[-1:] == (
                "datas",
            ):
                return call
    return None


def rest_selection_value(decorator: nodes.NodeNG) -> nodes.NodeNG | None:
    call = configured_decorator(decorator)
    if call is None:
        return None
    path, reexport = decorator_path(call)
    if interface_name(path, reexport) != "rest" or path[-1:] == ("datas",):
        return None
    return next(
        (
            keyword.value
            for keyword in call.keywords
            if keyword.arg == "operations"
        ),
        None,
    )


def known_rest_selection(decorator: nodes.NodeNG) -> bool:
    value = rest_selection_value(decorator)
    if value is None or (inferred := safe_infer(value)) is None:
        return False
    return not isinstance(inferred, nodes.Const) or inferred.value is not None


class RestSelectionTargetChecker(BaseChecker):
    name = "fastsprout-rest-selection-target"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9535": (
                "REST operation selection requires a DataS service",
                "invalid-rest-selection-target",
                "Apply REST operation selection to a DataS service.",
            )
        }

    def visit_classdef(self, node: nodes.ClassDef) -> None:
        if node.decorators is None or not any(
            rest_selection_value(item) is not None
            for item in node.decorators.nodes
        ):
            return
        if inherits_datas(node):
            return
        bases = inherited_bases(node)
        if (
            (node.bases and not bases)
            or any(
                len(inferred_bases(base)) != len(base.bases)
                for base in (node, *bases)
            )
            or any(base.decorators for base in bases)
        ):
            return
        self.check_target(node)

    def visit_functiondef(self, node: nodes.FunctionDef) -> None:
        self.check_target(node)

    visit_asyncfunctiondef = visit_functiondef

    def check_target(self, node: nodes.ClassDef | nodes.FunctionDef) -> None:
        if node.decorators is None:
            return
        decorators = node.decorators.nodes
        for index, decorator in enumerate(decorators):
            if not known_rest_selection(decorator):
                continue
            inner = decorators[index + 1 :]
            if datas_declaration(inner) is not None or any(
                interface_name(*decorator_path(item)) != "rest"
                for item in inner
            ):
                continue
            self.add_message("invalid-rest-selection-target", node=decorator)
