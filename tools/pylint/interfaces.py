"""Keep FastSprout interface decorator stacks in one source order."""

import astroid.nodes as nodes
from astroid.exceptions import TooManyLevelsError
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter

from fastsprout.interfaces.rest.rules import REST_MODES, valid_rest_stack

__all__ = ["InterfaceOrderChecker", "register"]

ORDER = ("all_in", "rest", "web", "grpc", "cli", "mcp", "tui", "events")
RANK = {name: index for index, name in enumerate(ORDER)}
NAMESPACE = ("fastsprout", "interfaces")


def import_from_path(
    name: str, binding: nodes.ImportFrom
) -> tuple[tuple[str, ...], bool]:
    try:
        parent = binding.root().relative_to_absolute_name(
            binding.modname or "", binding.level
        )
    except TooManyLevelsError:
        return (), False
    module = tuple(parent.split("."))
    for original, alias in binding.names:
        if (alias or original) == name:
            return ((*module, original), module == NAMESPACE)
    return (), False


def import_path(name: str, binding: nodes.Import) -> tuple[str, ...]:
    for original, alias in binding.names:
        root = original.split(".", 1)[0]
        if (alias or root) == name:
            return tuple(original.split(".")) if alias else (root,)
    return ()


def assigned_path(
    binding: nodes.AssignName, seen: set[int]
) -> tuple[tuple[str, ...], bool]:
    if id(binding) in seen or not isinstance(
        binding.parent, nodes.Assign | nodes.AnnAssign
    ):
        return (), False
    seen.add(id(binding))
    value = binding.parent.value
    if isinstance(value, nodes.Name | nodes.Attribute):
        return decorator_path(value, seen)
    if isinstance(value, nodes.Call):
        path, reexport = decorator_path(value.func, seen)
        mode = rest_mode(path)
        path_argument = (
            mode != "query"
            and len(value.args) == 1
            and isinstance(value.args[0], nodes.Const)
            and isinstance(value.args[0].value, str | type(None))
        )
        if mode is not None and (not value.args or path_argument):
            return path, reexport
    return (), False


def imported_path(
    name: nodes.Name, seen: set[int]
) -> tuple[tuple[str, ...], bool]:
    _, bindings = name.lookup(name.name)
    if len(bindings) != 1:
        return (), False
    binding = bindings[0]
    if isinstance(binding, nodes.ImportFrom):
        return import_from_path(name.name, binding)
    if isinstance(binding, nodes.Import):
        return import_path(name.name, binding), False
    if isinstance(binding, nodes.AssignName):
        return assigned_path(binding, seen)
    return (), False


def decorator_path(
    decorator: nodes.NodeNG,
    seen: set[int] | None = None,
) -> tuple[tuple[str, ...], bool]:
    target = decorator.func if isinstance(decorator, nodes.Call) else decorator
    attributes: list[str] = []
    while isinstance(target, nodes.Attribute):
        attributes.append(target.attrname)
        target = target.expr
    if not isinstance(target, nodes.Name):
        return (), False
    imported, reexport = imported_path(target, set() if seen is None else seen)
    return (*imported, *reversed(attributes)), reexport or imported == NAMESPACE


def interface_name(path: tuple[str, ...], reexport: bool) -> str | None:
    if path[:2] != NAMESPACE:
        return None
    tail = path[2:]
    if tail[:2] == ("common", "all_in"):
        return "all_in"
    if not tail or tail[0] not in RANK:
        return None
    if reexport or len(tail) == 1 or tail[0] == tail[1]:
        return tail[0]
    return None


def rest_mode(path: tuple[str, ...]) -> str | None:
    tail = path[2:]
    if tail[:2] == ("rest", "rest"):
        tail = tail[1:]
    if len(tail) == 2 and tail[1] in REST_MODES:
        return tail[1]
    return None


class InterfaceOrderChecker(BaseChecker):
    name = "fastsprout-interface-order"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs = {
            "C9513": (
                "Incompatible REST decorators on one action: %s",
                "incompatible-rest-decorators",
                "Only GET with query and PATCH with PUT can be combined.",
            ),
            "C9512": (
                "Interface decorators must follow this order: %s",
                "interface-decorator-order",
                "Keep FastSprout interface decorators in canonical order from top to bottom.",
            ),
        }

    def check_order(self, node: nodes.ClassDef | nodes.FunctionDef) -> None:
        if node.decorators is None:
            return
        names = []
        modes = []
        for decorator in node.decorators.nodes:
            path, reexport = decorator_path(decorator)
            if (name := interface_name(path, reexport)) is not None:
                names.append(name)
                if name == "rest" and (mode := rest_mode(path)) is not None:
                    modes.append(mode)
        self.check_rest(node, modes)
        self.report_order(node, names, node.decorators.fromlineno)

    def check_rest(
        self, node: nodes.ClassDef | nodes.FunctionDef, modes: list[str]
    ) -> None:
        if not valid_rest_stack(modes):
            self.add_message(
                "incompatible-rest-decorators",
                node=node,
                args=(", ".join(f"@rest.{mode}" for mode in modes),),
            )

    def report_order(
        self,
        node: nodes.ClassDef | nodes.FunctionDef,
        names: list[str],
        line: int,
    ) -> None:
        expected = sorted(names, key=RANK.__getitem__)
        if names != expected:
            self.add_message(
                "interface-decorator-order",
                node=node,
                line=line,
                args=(", ".join(f"@{name}" for name in expected),),
            )

    visit_classdef = check_order
    visit_functiondef = check_order
    visit_asyncfunctiondef = check_order


def register(linter: PyLinter) -> None:
    linter.register_checker(InterfaceOrderChecker(linter))
