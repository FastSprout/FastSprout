"""Check ownership of interface actions declared beside multiple modules."""

from collections.abc import Iterator
from itertools import chain
from pathlib import Path

import astroid.nodes as nodes
from astroid.bases import Instance
from astroid.exceptions import AstroidError
from astroid.manager import AstroidManager
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .modular_actions import interface_decorated
from .namespace_exposure import exposed_actions
from .namespace_imports import (
    attribute_calls,
    declared_values,
    import_sources,
    imported_calls,
    imported_submodules,
    same_project,
)

__all__ = ["NamespaceOwnershipChecker"]

MODULE_CLASS = "fastsprout.modular.implementation.module.Module"
NAMESPACE_METHOD = f"{MODULE_CLASS}.from_namespace"


def declared_facades(module: nodes.Module) -> set[nodes.ClassDef]:
    return nested_facades(module, set())


def nested_facades(
    module: nodes.Module, seen: set[nodes.Module]
) -> set[nodes.ClassDef]:
    if module in seen:
        return set()
    seen.add(module)
    facades = {
        facade
        for call in declared_calls(module)
        if isinstance(facade := call_facade(call), nodes.ClassDef)
    }
    for call in imported_calls(module):
        if isinstance(
            facade := call_facade(call), nodes.ClassDef
        ) and same_project(module, facade.root()):
            facades.add(facade)
    for imported in imported_submodules(module):
        facades.update(
            facade
            for facade in nested_facades(imported, seen)
            if same_project(module, facade.root())
        )
    return facades


def declared_calls(module: nodes.Module) -> Iterator[nodes.Call]:
    values = declared_values(module)
    calls = [value for value in values if isinstance(value, nodes.Call)]
    calls.extend(
        call
        for value in values
        for call in attribute_calls(module, value)
        if isinstance(facade := call_facade(call), nodes.ClassDef)
        and same_project(module, facade.root())
    )
    yield from dict.fromkeys(calls)


def call_facade(call: nodes.Call) -> nodes.ClassDef | None:
    constructor = safe_infer(call.func)
    argument = call_argument(call, "facade")
    facade = safe_infer(argument) if argument is not None else None
    if (
        isinstance(constructor, nodes.ClassDef)
        and constructor.qname() == MODULE_CLASS
        and isinstance(facade, nodes.ClassDef)
    ):
        return facade
    return custom_facade(call)


def call_argument(call: nodes.Call, name: str) -> nodes.NodeNG | None:
    if call.args:
        return call.args[0]
    return next(
        (item.value for item in call.keywords if item.arg == name), None
    )


def custom_facade(call: nodes.Call) -> nodes.ClassDef | None:
    value = safe_infer(call)
    if not isinstance(value, Instance):
        return None
    try:
        for field in ("facade", "settings", "configure", "__help__"):
            value.getattr(field)
        facade = next(value.igetattr("facade"), None)
    except AstroidError:
        return None
    return facade if isinstance(facade, nodes.ClassDef) else None


def declared_namespaces(module: nodes.Module) -> int:
    count = 0
    for value in declared_calls(module):
        constructor = safe_infer(value.func)
        name = call_argument(value, "namespace")
        if (
            isinstance(constructor, nodes.FunctionDef)
            and constructor.qname() == NAMESPACE_METHOD
            and (
                (isinstance(name, nodes.Name) and name.name == "__name__")
                or (isinstance(name, nodes.Const) and name.value == module.name)
            )
        ):
            count += 1
    return count


def ancestor_modules(
    module: nodes.Module, *, stop_at_project: bool = False
) -> Iterator[nodes.Module]:
    if not isinstance(module.file, str):
        return
    path = Path(module.file)
    directory = (
        path.parent.parent if path.name == "__init__.py" else path.parent
    )
    manager = AstroidManager()
    while (initializer := directory / "__init__.py").is_file():
        try:
            parent = manager.ast_from_file(str(initializer), source=True)
        except AstroidError:
            return
        yield parent
        if stop_at_project and (directory / "pyproject.toml").is_file():
            return
        directory = directory.parent


def ancestor_namespace(module: nodes.Module) -> bool:
    return any(
        declared_namespaces(parent) for parent in ancestor_modules(module)
    )


def ancestor_facades(module: nodes.Module) -> set[nodes.ClassDef]:
    return set().union(
        *(
            declared_facades(parent)
            for parent in ancestor_modules(module, stop_at_project=True)
        )
    )


def module_owners(module: nodes.Module) -> tuple[set[nodes.ClassDef], int]:
    facades = declared_facades(module)
    owners = len(facades) + declared_namespaces(module)
    if owners == 0:
        facades = ancestor_facades(module)
        local = {item for item in facades if item.root().name == module.name}
        owners = len(local or facades)
    return facades, owners


def interface_declarations(
    module: nodes.Module,
) -> Iterator[nodes.FunctionDef | nodes.ClassDef]:
    return (
        item
        for item in module.body
        if isinstance(item, nodes.FunctionDef | nodes.ClassDef)
        and interface_decorated(item)
    )


def imported_declarations(
    module: nodes.Module, facades: set[nodes.ClassDef]
) -> Iterator[tuple[nodes.NodeNG, nodes.FunctionDef | nodes.ClassDef]]:
    seen: set[str] = set()
    for statement, source in import_sources(module):
        if source.name in seen or source.name == module.name:
            continue
        seen.add(source.name)
        if module_owners(source)[1] or any(
            facade.root().name == source.name for facade in facades
        ):
            continue
        yield from (
            (statement, item) for item in interface_declarations(source)
        )


class NamespaceOwnershipChecker(BaseChecker):
    name = "fastsprout-namespace-ownership"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9517": (
                "Interface declaration %r has multiple possible module owners",
                "ambiguous-module-action",
                "Declare the action in a namespace owned by one module. Use a facade only for capabilities shared with other modules.",
            )
        }

    def visit_module(self, node: nodes.Module) -> None:
        declarations = interface_declarations(node)
        facades, owners = module_owners(node)
        if owners < 2 and not (owners and ancestor_namespace(node)):
            return
        exposed = exposed_actions(facades)
        exposed_names = {
            item.qname()
            for item in exposed
            if isinstance(item, nodes.ClassDef | nodes.FunctionDef)
        }
        for statement, declaration in chain(
            ((item, item) for item in declarations),
            imported_declarations(node, facades),
        ):
            if declaration.qname() not in exposed_names:
                self.add_message(
                    "ambiguous-module-action",
                    node=statement,
                    args=(declaration.name,),
                )
