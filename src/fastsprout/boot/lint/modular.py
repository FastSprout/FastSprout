"""Check imports and statically identifiable action re-exports."""

import importlib.metadata as metadata
import json
from collections.abc import Iterator, Sequence
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import url2pathname

import astroid.nodes as nodes
from astroid import MANAGER
from astroid.exceptions import AstroidError, AstroidImportError
from pylint.checkers import BaseChecker
from pylint.checkers.utils import decorated_with_property
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from fastsprout.boot.constants import MODULE_ENTRY_POINT
from fastsprout.boot.implementation.entry_points import module_entry_points

from .facade_fields import returned_value
from .modular_actions import (
    ReexportSource,
    action_decorated,
    dependency_facade,
    facade_reexport,
    interface_decorated,
    is_facade_class,
    reexport_source,
    stored_dependency,
)
from .namespace import declared_facades

__all__ = ["ModuleBoundaryChecker", "module_contract_entries"]


def receiver_facade(
    owner: nodes.ClassDef, method: nodes.FunctionDef, receiver: nodes.NodeNG
) -> nodes.ClassDef | None:
    return (
        dependency_facade(method, receiver)
        if isinstance(receiver, nodes.Name)
        else stored_dependency(owner, receiver)
    )


def module_contract_entries() -> Iterator[metadata.EntryPoint]:
    for distribution in metadata.distributions():
        entries, _ = module_entry_points(distribution)
        yield from entries.select(group=MODULE_ENTRY_POINT)


def facade_names(entries: Sequence[metadata.EntryPoint]) -> set[str]:
    result: set[str] = set()
    for entry in entries:
        try:
            target = entry.attr
            if not target or "." in target:
                continue
            module = MANAGER.ast_from_module_name(entry.module)
            classes = {
                value.qname()
                for value in module.igetattr(target)
                if isinstance(value, nodes.ClassDef)
            }
        except (AstroidError, AttributeError):
            continue
        if len(classes) == 1:
            result.update(classes)
    return result


def recorded_sources(
    distributions: set[metadata.Distribution],
) -> dict[Path, set[str]]:
    owners: dict[Path, set[str]] = {}
    for distribution in distributions:
        for file in distribution.files or ():
            if file.suffix in {".py", ".pyi"}:
                path = Path(str(distribution.locate_file(file))).resolve()
                owners.setdefault(path, set()).add(distribution.name)
    return owners


def editable_source(distribution: metadata.Distribution) -> Path | None:
    try:
        origin = json.loads(distribution.read_text("direct_url.json") or "{}")
        if origin["dir_info"]["editable"] is not True:
            return None
        url = urlsplit(origin["url"])
    except (OSError, KeyError, TypeError, ValueError):
        return None
    if url.scheme != "file" or url.netloc not in {"", "localhost"}:
        return None
    return Path(url2pathname(url.path)).resolve()


def imported_modules(
    node: nodes.Import | nodes.ImportFrom, target: nodes.Module
) -> Iterator[nodes.Module]:
    if not isinstance(node, nodes.ImportFrom) or not target.package:
        yield target
        return
    for imported, _ in node.names:
        try:
            inferred = tuple(target.igetattr(imported))
        except AstroidError:
            inferred = ()
        yield (
            inferred[0]
            if len(inferred) == 1 and isinstance(inferred[0], nodes.Module)
            else target
        )


class ModuleBoundaryChecker(BaseChecker):
    name = "fastsprout-module-boundary"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "E9508": (
                "%s re-exports the action group %s",
                "foreign-module-action-group",
                "Call an action group through its owning module's facade.",
            ),
            "E9509": (
                "Import %s through its module's public facade",
                "module-boundary",
                "Module consumers must import public capabilities through the facade.",
            ),
            "E9510": (
                "%s re-exports the action %s",
                "foreign-module-action",
                "Call an action through its owning module's facade.",
            ),
            "E9514": (
                "Facade method %s implements an action",
                "facade-action-method",
                "Implement the action separately and expose it as a facade field.",
            ),
        }

    def open(self) -> None:
        self.entries: tuple[metadata.EntryPoint, ...] = tuple(
            module_contract_entries()
        )
        self.public_modules: set[str] = {
            entry.value.partition(":")[0].strip() for entry in self.entries
        }
        distributions = {
            entry.dist for entry in self.entries if entry.dist is not None
        }
        self.owners: dict[Path, set[str]] = recorded_sources(distributions)
        self.editable: dict[Path, set[str]] = {}
        for distribution in distributions:
            project = editable_source(distribution)
            if project is not None:
                self.editable.setdefault(project, set()).add(distribution.name)
        self.facades: set[str] | None = None

    def visit_functiondef(self, node: nodes.FunctionDef) -> None:
        if not (
            isinstance(owner := node.parent, nodes.ClassDef)
            and (action_decorated(node) or interface_decorated(node))
        ):
            return
        if self.facades is None:
            self.facades = facade_names(self.entries)
        if is_facade_class(owner, self.facades):
            self.add_message(
                "facade-action-method", node=node, args=(node.name,)
            )

    visit_asyncfunctiondef = visit_functiondef

    def owner(self, module: nodes.Module) -> str | None:
        if module.file is None:
            return None
        path = Path(module.file).resolve()
        owners = self.owners.get(path)
        if owners is None:
            owners = next(
                (
                    self.editable[parent]
                    for parent in path.parents
                    if parent in self.editable
                ),
                set(),
            )
        return next(iter(owners)) if len(owners) == 1 else None

    def visit_import(self, node: nodes.Import) -> None:
        for name, _ in node.names:
            self.check_import(node, name)

    def visit_importfrom(self, node: nodes.ImportFrom) -> None:
        self.check_import(node, None)

    def check_import(
        self, node: nodes.Import | nodes.ImportFrom, name: str | None
    ) -> None:
        consumer = self.owner(node.root())
        if consumer is None:
            return
        try:
            target = node.do_import_module(name)
        except AstroidImportError:
            return
        for module in imported_modules(node, target):
            self.check_boundary(node, consumer, module)

    def check_boundary(
        self,
        node: nodes.Import | nodes.ImportFrom,
        consumer: str,
        target: nodes.Module,
    ) -> None:
        provider = self.owner(target)
        if (
            target.name not in self.public_modules
            and provider is not None
            and provider != consumer
        ):
            self.add_message("module-boundary", node=node, args=(target.name,))

    def visit_assignattr(self, node: nodes.AssignAttr) -> None:
        method = node.scope()
        if not (
            isinstance(method, nodes.FunctionDef)
            and method.name == "__init__"
            and isinstance(owner := method.parent, nodes.ClassDef)
            and isinstance(node.expr, nodes.Name)
            and node.expr.name == "self"
            and not node.attrname.startswith("_")
            and any(
                isinstance(binding.parent, nodes.AnnAssign)
                for binding in owner.locals.get(node.attrname, ())
            )
            and isinstance(node.parent, nodes.Assign | nodes.AnnAssign)
            and (source := reexport_source(node.parent.value)) is not None
        ):
            return
        self.check_reexport(
            node,
            owner,
            method,
            source,
            node.as_string(),
        )

    def visit_return(self, node: nodes.Return) -> None:
        method = node.scope()
        if (
            isinstance(method, nodes.FunctionDef)
            and not method.name.startswith("_")
            and decorated_with_property(method)
            and isinstance(owner := method.parent, nodes.ClassDef)
            and (source := reexport_source(returned_value(node.value, method)))
            is not None
        ):
            self.check_reexport(
                node,
                owner,
                method,
                source,
                f"self.{method.name}",
            )

    def check_reexport(
        self,
        node: nodes.AssignAttr | nodes.Return,
        owner: nodes.ClassDef,
        method: nodes.FunctionDef,
        source: ReexportSource,
        target: str,
    ) -> None:
        dependency = receiver_facade(owner, method, source.receiver)
        name, member = source.member, None
        if dependency is None and isinstance(
            group := source.receiver, nodes.Attribute
        ):
            dependency = receiver_facade(owner, method, group.expr)
            name, member = group.attrname, source.member
        if dependency is None or dependency.qname() == owner.qname():
            return
        if self.facades is None:
            self.facades = facade_names(self.entries)
        facades = self.facades | {
            item.qname() for item in declared_facades(node.root())
        }
        if {owner.qname(), dependency.qname()} <= facades and (
            message := facade_reexport(dependency, name, member)
        ):
            self.add_message(
                message,
                node=node,
                args=(target, source.expression.as_string()),
            )
