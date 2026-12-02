"""Find installed module dependencies from distribution metadata."""

import importlib.metadata as metadata
from collections.abc import Sequence
from graphlib import CycleError, TopologicalSorter
from typing import NamedTuple, TypeGuard

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name
from pydantic_settings import BaseSettings

from fastsprout.boot.constants import (
    IMPLEMENTATION_ENTRY_POINT,
    MODULE_ENTRY_POINT,
)
from fastsprout.core import FastSproutError
from fastsprout.modular import Facadeable, Moduleable

__all__ = ["ModuleGraph"]

type Module = Moduleable[Facadeable, BaseSettings]


class Package(NamedTuple):
    distribution: metadata.Distribution
    contract: metadata.EntryPoint
    implementation: metadata.EntryPoint | None


def module_packages() -> dict[str, Package]:
    packages: dict[str, Package] = {}
    for distribution in metadata.distributions():
        contracts = {
            entry.name: entry
            for entry in distribution.entry_points
            if entry.group == MODULE_ENTRY_POINT
        }
        implementations = {
            entry.name: entry
            for entry in distribution.entry_points
            if entry.group == IMPLEMENTATION_ENTRY_POINT
        }
        for name, contract in contracts.items():
            package_name = str(canonicalize_name(distribution.metadata["Name"]))
            if package_name in packages:
                raise FastSproutError(
                    f"Multiple module entry points in {package_name}"
                )
            packages[package_name] = Package(
                distribution, contract, implementations.get(name)
            )
    return packages


def dependencies(distribution: metadata.Distribution) -> list[str]:
    result: list[str] = []
    for text in distribution.requires or ():
        try:
            requirement = Requirement(text)
        except InvalidRequirement as error:
            raise FastSproutError(
                f"Invalid dependency in {distribution.metadata['Name']}: {text}"
            ) from error
        if requirement.marker is None or requirement.marker.evaluate():
            result.append(str(canonicalize_name(requirement.name)))
    return result


def is_facade(value: object) -> TypeGuard[type[Facadeable]]:
    return isinstance(value, type) and callable(
        getattr(value, "__help__", None)
    )


def load_entry(entry: metadata.EntryPoint) -> object:
    try:
        return entry.load()
    except Exception as error:
        raise FastSproutError(
            f"Cannot load entry point {entry.name}: {entry.value}"
        ) from error


def load_facade(entry: metadata.EntryPoint) -> type[Facadeable]:
    candidate = load_entry(entry)
    if not is_facade(candidate):
        raise FastSproutError(f"Invalid facade entry point: {entry.name}")
    return candidate


def is_module(value: object) -> TypeGuard[Module]:
    names = ("facade", "settings", "configure", "__help__")
    if not all(hasattr(value, name) for name in names):
        return False
    fields: dict[str, object] = {
        name: getattr(value, name, None) for name in names
    }
    return (
        is_facade(fields["facade"])
        and (
            fields["settings"] is None
            or isinstance(fields["settings"], BaseSettings)
        )
        and (fields["configure"] is None or callable(fields["configure"]))
        and callable(fields["__help__"])
    )


class ModuleGraph:
    def __init__(self, selected: Sequence[Module]) -> None:
        self.packages: dict[str, Package] = (
            module_packages() if selected else {}
        )
        self.modules: dict[type[Facadeable], Module] = {}
        for module in selected:
            self.select(module)
        self.owners: dict[type[Facadeable], set[str]] = {}
        self.edges: dict[type[Facadeable], set[type[Facadeable]]] = {}
        self.find_owners()

    def find_owners(self) -> None:
        for name, package in self.packages.items():
            try:
                facade = load_facade(package.contract)
            except FastSproutError:
                continue
            self.owners.setdefault(facade, set()).add(name)

    def select(self, module: Module) -> None:
        previous = self.modules.get(module.facade)
        if previous is not None and previous is not module:
            raise FastSproutError(
                f"Conflicting declarations for {module.facade.__qualname__}"
            )
        self.modules[module.facade] = module

    def add(self, facade: type[Facadeable], name: str) -> None:
        package = self.packages[name]
        dependency = load_facade(package.contract)
        self.owner(dependency)
        if dependency not in self.modules:
            if package.implementation is None:
                raise FastSproutError(
                    f"No local implementation for module {name}"
                )
            candidate = load_entry(package.implementation)
            if not is_module(candidate) or candidate.facade is not dependency:
                raise FastSproutError(
                    "Module implementation does not match its facade"
                )
            self.modules[dependency] = candidate
        self.edges[facade].add(dependency)
        self.visit(dependency)

    def owner(self, facade: type[Facadeable]) -> str | None:
        owners = self.owners.get(facade, set())
        if len(owners) > 1:
            names = ", ".join(sorted(owners))
            raise FastSproutError(
                f"Multiple distributions expose {facade.__qualname__}: {names}"
            )
        return next(iter(owners), None)

    def visit(self, facade: type[Facadeable]) -> None:
        if facade in self.edges:
            return
        self.edges[facade] = set()
        owner = self.owner(facade)
        if owner is None:
            return
        for name in dependencies(self.packages[owner].distribution):
            if name in self.packages:
                self.add(facade, name)

    def dependencies(self, facade: type[Facadeable]) -> set[type[Facadeable]]:
        return self.edges[facade]

    def order(self) -> tuple[Module, ...]:
        for facade in tuple(self.modules):
            self.visit(facade)
        try:
            return tuple(
                self.modules[facade]
                for facade in TopologicalSorter(self.edges).static_order()
            )
        except CycleError as error:
            raise FastSproutError("Cyclic module dependencies") from error
