"""Describe installed public module contracts for MkDocs."""

import sys
from collections.abc import Callable, Iterable, Iterator
from enum import Enum
from importlib import import_module
from inspect import get_annotations, getattr_static, isfunction, unwrap
from types import ModuleType, SimpleNamespace
from typing import get_args, get_type_hints

from fastsprout.actions.action import FunctionAction
from fastsprout.core import BaseSchema, Schema
from fastsprout.interfaces.common import BoundAction
from fastsprout.modular import Facadeable
from fastsprout.modular.implementation.namespace import (
    facade_members,
    namespace_member,
)
from fastsprout.modular.implementation.package_discovery import (
    loaded_children,
    module_facades,
    owned_namespaces,
    package_namespaces,
)

from .discovery import ModuleGraph
from .inspection import module_selection
from .interface_documentation import interface_documentation
from .runtime import Boot

__all__ = ["documentation"]

OPTIONS = (
    "    options:\n"
    "      show_root_heading: true\n"
    "      show_if_no_docstring: true\n"
    "      show_signature_annotations: true\n"
    "      show_source: false\n"
)


def service_types(facade: type[Facadeable]) -> set[type[object]]:
    pending: list[object] = []
    for base in facade.__mro__:
        owners: list[type[object] | Callable[..., object]] = [
            base,
            *(
                value.fget
                for name, value in vars(base).items()
                if not name.startswith("_")
                and isinstance(value, property)
                and value.fget is not None
            ),
        ]
        for owner in owners:
            pending.extend(
                value
                for name, value in annotations(owner).items()
                if not name.startswith("_")
            )
    services: set[type[object]] = set()
    while pending:
        candidate = pending.pop()
        pending.extend(get_args(candidate))
        if isinstance(candidate, type) and (
            getattr_static(candidate, "__action_group__", False)
            or getattr_static(candidate, "_is_protocol", False)
        ):
            services.add(candidate)
    return services


def annotations(
    owner: type[object] | Callable[..., object],
) -> dict[str, object]:
    try:
        return get_annotations(owner, eval_str=True)
    except NameError:
        namespace = vars(sys.modules[owner.__module__])
        return {
            name: resolve_annotation(value, namespace)
            for name, value in get_annotations(owner).items()
        }


def resolve_annotation(value: object, namespace: dict[str, object]) -> object:
    if not isinstance(value, str):
        return value
    try:
        resolved: object = get_type_hints(
            SimpleNamespace(__annotations__={"value": value}),
            globalns=namespace,
            include_extras=True,
        )["value"]
        return resolved
    except (AttributeError, NameError, SyntaxError, TypeError):
        return value


def importable_name(value: type[object]) -> str | None:
    current: object = sys.modules.get(value.__module__)
    for part in value.__qualname__.split("."):
        current = getattr_static(current, part, None)
    if current is value:
        return f"{value.__module__}.{value.__qualname__}"
    return None


def service_annotations(groups: set[type[object]]) -> Iterator[object]:
    for group in groups:
        members = {
            name: value
            for base in reversed(group.__mro__)
            for name, value in vars(base).items()
        }
        for name, value in members.items():
            if isinstance(value, staticmethod | classmethod):
                value = value.__func__
            if (
                not name.startswith("_")
                and (isfunction(value) or isinstance(value, FunctionAction))
                and isfunction(target := unwrap(value))
            ):
                yield from annotations(target).values()


def schema_annotations(schema: type[object]) -> Iterator[object]:
    fields = {
        name: value
        for base in reversed(schema.__mro__)
        if base not in (Schema, BaseSchema) and issubclass(base, Schema)
        for name, value in annotations(base).items()
    }
    yield from (
        value for name, value in fields.items() if not name.startswith("_")
    )


def service_contracts(groups: set[type[object]]) -> set[type[object]]:
    return typed_contracts(service_annotations(groups))


def typed_contracts(values: Iterable[object]) -> set[type[object]]:
    pending = list(values)
    contracts: set[type[object]] = set()
    while pending:
        candidate = pending.pop()
        pending.extend(get_args(candidate))
        if (
            isinstance(candidate, type)
            and issubclass(candidate, Schema | Enum)
            and candidate not in (Schema, BaseSchema, Enum)
            and candidate not in contracts
        ):
            contracts.add(candidate)
            if issubclass(candidate, Schema):
                pending.extend(schema_annotations(candidate))
    return contracts


def facade_exports(
    graph: ModuleGraph, facade: type[Facadeable], *, services: bool
) -> tuple[str, tuple[str, ...]]:
    owner = graph.owner(facade)
    entry = graph.selected_package(owner).contract if owner else None
    name = entry.module if entry else facade.__module__
    facade_name = entry.attr if entry else facade.__qualname__
    namespace = sys.modules.get(name)
    exports: object = vars(namespace).get("__all__", ()) if namespace else ()
    if not isinstance(exports, list | tuple):
        exports = ()
    names = [name for name in exports if isinstance(name, str)]
    if facade_name and facade_name not in names:
        names.insert(0, facade_name)
    groups = service_types(facade)
    members = tuple(
        f"{name}.{member}"
        for member in dict.fromkeys(names)
        if services
        or not isinstance(namespace, ModuleType)
        or not isinstance(value := vars(namespace).get(member), type)
        or value not in groups
    )
    exported = {
        vars(namespace).get(member)
        for member in names
        if isinstance(namespace, ModuleType)
        and isinstance(vars(namespace).get(member), type)
    }
    referenced = service_contracts(groups)
    if services:
        referenced.update(groups)
    members += tuple(
        sorted(
            path
            for value in referenced - exported
            if (path := importable_name(value)) is not None
        )
    )
    return owner or f"{facade.__module__}.{facade.__qualname__}", members


def namespace_members(
    name: str, *, omit: frozenset[int] = frozenset(), children: bool = True
) -> Iterator[tuple[str, type[object] | BoundAction]]:
    # pylint: disable-next=lazy-import
    namespace = import_module(name)
    for source in (
        namespace,
        *(loaded_children(namespace) if children else ()),
    ):
        declarations = {
            id(member): (name, member) for name, member in vars(source).items()
        }
        for member_name, member in declarations.values():
            selected = namespace_member(member, source.__name__, source, omit)
            if selected is not None:
                yield f"{source.__name__}.{member_name}", selected


def namespace_exports(
    name: str,
    *,
    services: bool,
    omit: frozenset[int] = frozenset(),
    children: bool = True,
) -> Iterator[str]:
    contracts: set[type[object]] = set()
    for path, selected in namespace_members(name, omit=omit, children=children):
        if services or not isinstance(selected, type):
            yield path
        if isinstance(selected, type):
            contracts.update(service_contracts({selected}))
        elif isfunction(target := unwrap(selected.action)):
            contracts.update(typed_contracts(annotations(target).values()))
    yield from sorted(
        contract_name
        for contract in contracts
        if (contract_name := importable_name(contract)) is not None
    )


def facade_namespace_exports(
    graph: ModuleGraph,
    facade: type[Facadeable],
    peers: set[type[Facadeable]],
    *,
    services: bool,
) -> Iterator[str]:
    if "<locals>" in facade.__qualname__:
        return
    namespace = sys.modules.get(facade.__module__)
    if not isinstance(namespace, ModuleType):
        return
    owner = graph.owner(facade)
    distribution = graph.selected_package(owner).distribution if owner else None
    sources = package_namespaces(namespace, distribution, facade)
    owners = {source.__name__ for source in sources}
    declarations = {
        source: module_facades(source, owners | {facade.__module__})
        for source in sources
    }
    facades = set().union(*declarations.values())
    facades.update(peer for peer in peers if peer.__module__ in owners)
    facades.add(facade)
    omit = frozenset(facade_members(facades))
    for source, ambiguous in owned_namespaces(declarations, facades, facade):
        if not ambiguous:
            yield from namespace_exports(
                source.__name__, services=services, omit=omit, children=False
            )


def documentation(boot: Boot, *, services: bool = True) -> str:
    """Generate references for selected facades and installed dependencies."""
    graph, namespaces = module_selection(boot)
    sections = ["# Module API\n"]
    modules = graph.order()
    peers = {module.facade for module in modules}
    for module in modules:
        owner, exports = facade_exports(graph, module.facade, services=services)
        sections.append(f"## {owner}\n")
        declarations = facade_namespace_exports(
            graph, module.facade, peers, services=services
        )
        sections.extend(
            f"::: {name}\n{OPTIONS}"
            for name in dict.fromkeys((*exports, *declarations))
        )
    for name in namespaces:
        sections.append(f"## {name}\n")
        sections.extend(
            f"::: {member}\n{OPTIONS}"
            for member in namespace_exports(name, services=services)
        )
    if interfaces := interface_documentation(boot, graph):
        sections.append(interfaces)
    return "\n".join(sections)
