"""Describe installed public module contracts for MkDocs."""

import sys
from collections.abc import Callable, Iterator
from importlib import import_module
from inspect import get_annotations, getattr_static
from types import ModuleType
from typing import get_args

from fastsprout.modular import Facadeable
from fastsprout.modular.implementation.namespace import namespace_member
from fastsprout.modular.implementation.package_discovery import loaded_children

from .discovery import ModuleGraph
from .inspection import module_selection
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
                for value in vars(base).values()
                if isinstance(value, property) and value.fget is not None
            ),
        ]
        for owner in owners:
            pending.extend(annotations(owner))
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


def annotations(owner: type[object] | Callable[..., object]) -> list[object]:
    try:
        return list(get_annotations(owner, eval_str=True).values())
    except NameError:
        namespace = vars(sys.modules[owner.__module__])
        return [
            namespace.get(value, value) if isinstance(value, str) else value
            for value in get_annotations(owner).values()
        ]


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
    groups = service_types(facade) if not services else set()
    return owner or f"{facade.__module__}.{facade.__qualname__}", tuple(
        f"{name}.{member}"
        for member in dict.fromkeys(names)
        if services
        or not isinstance(namespace, ModuleType)
        or not isinstance(value := vars(namespace).get(member), type)
        or value not in groups
    )


def namespace_exports(name: str, *, services: bool) -> Iterator[str]:
    # pylint: disable-next=lazy-import
    namespace = import_module(name)
    for source in (namespace, *loaded_children(namespace)):
        for member_name, member in vars(source).items():
            selected = namespace_member(
                member, source.__name__, source, frozenset()
            )
            if selected is not None and (
                services or not isinstance(selected, type)
            ):
                yield f"{source.__name__}.{member_name}"


def documentation(boot: Boot, *, services: bool = True) -> str:
    """Generate references for selected facades and installed dependencies."""
    graph, namespaces = module_selection(boot)
    sections = ["# Module API\n"]
    for module in graph.order():
        owner, exports = facade_exports(graph, module.facade, services=services)
        sections.append(f"## {owner}\n")
        sections.extend(f"::: {name}\n{OPTIONS}" for name in exports)
    for name in namespaces:
        sections.append(f"## {name}\n")
        sections.extend(
            f"::: {member}\n{OPTIONS}"
            for member in namespace_exports(name, services=services)
        )
    return "\n".join(sections)
