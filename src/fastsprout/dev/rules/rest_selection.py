"""Check where interface DataS operation selections are applied."""

from collections.abc import Iterable

import astroid.nodes as nodes
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from fastsprout.core import FastSproutError
from fastsprout.interfaces.common.groups import datas_names

from .interface_decorators import (
    configured_decorator,
    decorator_path,
    inferred_bases,
    inherited_bases,
    inherits_datas,
    interface_name,
)

__all__ = [
    "RESTSelectionTargetChecker",
    "group_targets",
    "is_selection",
    "rest_selection_value",
]


def literal_names(items: Iterable[object]) -> set[str] | None:
    result: set[str] = set()
    for item in items:
        if not isinstance(item, nodes.Const) or not isinstance(item.value, str):
            return None
        result.add(item.value)
    return result


def group_targets(call: nodes.Call) -> frozenset[str] | None:
    """Defer dynamic selections to binding."""
    groups = literal_names(call.args)
    excluded = next(
        (kw.value for kw in call.keywords if kw.arg == "exclude"), None
    )
    if groups is None or (
        excluded is not None and not isinstance(excluded, nodes.Set)
    ):
        return None
    exclude = literal_names(excluded.elts) if excluded else set()
    if exclude is None:
        return None
    try:
        return datas_names(tuple(groups), exclude)
    except FastSproutError:
        return frozenset()


def rest_selection_value(decorator: nodes.NodeNG) -> nodes.NodeNG | None:
    call = configured_decorator(decorator)
    if call is None:
        return None
    path, reexport = decorator_path(call)
    name = interface_name(path, reexport)
    if path[-1:] != ("datas",) or (
        name != "rest"
        and (name != "all_in" or "rest" not in (group_targets(call) or ()))
    ):
        return None
    return next(
        (
            keyword.value
            for keyword in call.keywords
            if keyword.arg == "operations"
        ),
        None,
    )


def is_selection(decorator: nodes.NodeNG) -> bool:
    call = configured_decorator(decorator)
    if call is None:
        return False
    path, reexport = decorator_path(call)
    return (
        path[-1:] == ("datas",) and interface_name(path, reexport) is not None
    )


class RESTSelectionTargetChecker(BaseChecker):
    name = "fastsprout-rest-selection-target"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9535": (
                "Interface operation selection requires a DataS service",
                "invalid-rest-selection-target",
                "Apply .datas(operations=...) to a DataS service.",
            )
        }

    def visit_classdef(self, node: nodes.ClassDef) -> None:
        if node.decorators is None or not any(
            is_selection(item) for item in node.decorators.nodes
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
            if not is_selection(decorator):
                continue
            inner = decorators[index + 1 :]
            if any(
                interface_name(*decorator_path(item)) is None
                and not is_selection(item)
                for item in inner
            ):
                continue
            self.add_message("invalid-rest-selection-target", node=decorator)
