"""Find installed module dependencies from distribution metadata."""

import importlib.metadata as metadata
from collections.abc import Sequence
from graphlib import CycleError, TopologicalSorter
from typing import NamedTuple, TypeGuard

from packaging.utils import canonicalize_name
from pydantic_settings import BaseSettings

from fastsprout.boot.constants import (
    IMPLEMENTATION_ENTRY_POINT,
    MODULE_ENTRY_POINT,
)
from fastsprout.core import FastSproutError
from fastsprout.modular import Facadeable, Moduleable
from fastsprout.modular.implementation.activation import validate_configuration

from .entry_points import (
    DistributionMetadataError,
    EntryPointError,
    distribution_name,
    has_contract_metadata,
    known_module,
    provided_extras,
    requirements,
)
from .selected_header import safe_entry_points, validate_selected_header

__all__ = ["ModuleGraph"]

type Module = Moduleable[Facadeable, BaseSettings]


class Package(NamedTuple):
    distribution: metadata.Distribution
    contract: metadata.EntryPoint
    implementations: tuple[metadata.EntryPoint, ...]
    entry_point_error: EntryPointError | None
    metadata_error: DistributionMetadataError | None


def module_packages(
    selected: Sequence[Module],
) -> tuple[dict[str, list[Package]], list[Package], dict[str, EntryPointError]]:
    packages: dict[str, list[Package]] = {}
    unnamed: list[Package] = []
    unreadable: dict[str, EntryPointError] = {}
    facades = tuple(
        facade
        for module in selected
        if isinstance(facade := getattr(module, "facade", None), type)
    )
    for distribution in metadata.distributions():
        entries, entry_point_error = safe_entry_points(distribution)
        validate_selected_header(distribution, facades, entry_point_error)
        name, metadata_error = (
            distribution_name(distribution)
            if has_contract_metadata(entries, entry_point_error)
            else (None, None)
        )
        contracts = entries.select(group=MODULE_ENTRY_POINT)
        implementations = entries.select(group=IMPLEMENTATION_ENTRY_POINT)
        candidates = [
            Package(
                distribution,
                contract,
                tuple(
                    entry
                    for entry in implementations
                    if entry.name == contract.name
                ),
                entry_point_error,
                metadata_error,
            )
            for contract in contracts
        ]
        if not name:
            unnamed.extend(candidates)
        elif candidates:
            packages.setdefault(canonicalize_name(name), []).extend(candidates)
        elif entry_point_error is not None:
            unreadable[canonicalize_name(name)] = entry_point_error
    return packages, unnamed, unreadable


def is_facade(value: object) -> TypeGuard[type[Facadeable]]:
    return isinstance(value, type) and callable(
        getattr(value, "__help__", None)
    )


def load_entry(entry: metadata.EntryPoint) -> object:
    try:
        return entry.load()
    except (Exception, SystemExit) as error:
        raise FastSproutError(
            f"Cannot load entry point {entry.name}: {entry.value}"
        ) from error


def load_facade(entry: metadata.EntryPoint) -> type[Facadeable]:
    candidate = load_entry(entry)
    if not is_facade(candidate):
        raise FastSproutError(f"Invalid facade entry point: {entry.name}")
    return candidate


def check_implementation(
    value: object, facade: type[Facadeable]
) -> TypeGuard[Module]:
    missing = object()
    settings = getattr(value, "settings", missing)
    configure = getattr(value, "configure", missing)
    if (
        getattr(value, "facade", None) is not facade
        or settings is missing
        or configure is missing
        or not callable(getattr(value, "__help__", None))
    ):
        return False
    validate_configuration(settings, configure)
    return True


def load_implementation(
    package: Package, name: str, facade: type[Facadeable]
) -> Module:
    match package.implementations:
        case (implementation,):
            candidate = load_entry(implementation)
        case ():
            raise FastSproutError(f"No local implementation for module {name}")
        case _:
            raise FastSproutError(f"Multiple module implementations in {name}")
    if not check_implementation(candidate, facade):
        raise FastSproutError("Module implementation does not match its facade")
    return candidate


class ModuleGraph:
    def __init__(
        self, selected: Sequence[Module], internal: Sequence[Module] = ()
    ) -> None:
        self.packages: dict[str, list[Package]]
        self.unnamed: list[Package]
        self.unreadable: dict[str, EntryPointError]
        self.packages, self.unnamed, self.unreadable = (
            module_packages((*selected, *internal))
            if selected
            else ({}, [], {})
        )
        self.modules: dict[type[Facadeable], Module] = {}
        for module in selected:
            self.select(module)
        self.roots: tuple[type[Facadeable], ...] = tuple(self.modules)
        for module in internal:
            self.select(module)
        self.owners: dict[type[Facadeable], set[str]] = {}
        self.edges: dict[type[Facadeable], set[type[Facadeable]]] = {}
        self.visited: set[tuple[type[Facadeable], str]] = set()
        self.unnamed_facades: dict[
            type[Facadeable], DistributionMetadataError | None
        ] = {}
        self.find_unnamed_facades()
        self.find_owners()

    def find_unnamed_facades(self) -> None:
        for package in self.unnamed:
            try:
                facade = load_facade(package.contract)
            except FastSproutError:
                continue
            self.unnamed_facades[facade] = package.metadata_error

    def find_owners(self) -> None:
        for name, packages in self.packages.items():
            for package in packages:
                try:
                    facade = load_facade(package.contract)
                except FastSproutError:
                    continue
                self.owners.setdefault(facade, set()).add(name)

    def select(self, module: Module) -> None:
        facade: object = getattr(module, "facade", None)
        if not is_facade(facade):
            raise FastSproutError("Invalid module facade")
        previous = self.modules.get(facade)
        if previous is not None and previous is not module:
            raise FastSproutError(
                f"Conflicting declarations for {facade.__qualname__}"
            )
        self.modules[facade] = module

    def selected_package(self, name: str) -> Package:
        entries = self.packages.get(name, [])
        if len(entries) > 1:
            raise FastSproutError(f"Multiple module entry points in {name}")
        invalid = self.unreadable.get(name)
        if invalid is None and entries:
            invalid = entries[0].entry_point_error
        if invalid is not None:
            kind, error = invalid
            raise FastSproutError(
                f"Invalid module {kind} metadata in {name}"
            ) from error
        return entries[0]

    def add(
        self, facade: type[Facadeable], name: str, extras: set[str]
    ) -> None:
        package = self.selected_package(name)
        dependency = load_facade(package.contract)
        self.owner(dependency)
        if dependency not in self.modules:
            self.modules[dependency] = load_implementation(
                package, name, dependency
            )
        if dependency is not facade or not extras:
            self.edges[facade].add(dependency)
        self.visit(dependency)
        for extra in provided_extras(package.distribution, extras, name):
            self.visit(dependency, extra)

    def owner(self, facade: type[Facadeable]) -> str | None:
        if facade in self.unnamed_facades:
            if (error := self.unnamed_facades[facade]) is not None:
                raise FastSproutError(
                    "Cannot read distribution metadata for "
                    f"{facade.__module__}.{facade.__qualname__}"
                ) from error
            raise FastSproutError(
                f"Missing distribution name for {facade.__qualname__}"
            )
        owners = self.owners.get(facade, set())
        if len(owners) > 1:
            names = ", ".join(sorted(owners))
            raise FastSproutError(
                f"Multiple distributions expose {facade.__qualname__}: {names}"
            )
        return next(iter(owners), None)

    def distribution(
        self, facade: type[Facadeable]
    ) -> metadata.Distribution | None:
        owner = self.owner(facade)
        return (
            None if owner is None else self.selected_package(owner).distribution
        )

    def visit(self, facade: type[Facadeable], extra: str = "") -> None:
        if (facade, extra) in self.visited:
            return
        self.visited.add((facade, extra))
        self.edges.setdefault(facade, set())
        distribution = self.distribution(facade)
        if distribution is None:
            return
        for requirement in requirements(
            distribution, extra, self.owner(facade) or facade.__qualname__
        ):
            name = canonicalize_name(requirement.name)
            discovered = name in self.packages or name in self.unreadable
            if known_module(name, discovered):
                self.add(facade, name, requirement.extras)

    def dependencies(self, facade: type[Facadeable]) -> set[type[Facadeable]]:
        return self.edges[facade]

    def undeclared(self, facade: type[Facadeable]) -> set[type[Facadeable]]:
        return (
            (self.owners.keys() | self.modules.keys())
            - self.dependencies(facade)
            - {facade}
        )

    def collect(self) -> tuple[Module, ...]:
        for facade in self.roots:
            self.visit(facade)
        for item in self.modules.keys() - self.edges.keys():
            raise FastSproutError(f"Unused internal module {item.__qualname__}")
        return tuple(self.modules.values())

    def order(self) -> tuple[Module, ...]:
        self.collect()
        try:
            return tuple(
                self.modules[facade]
                for facade in TopologicalSorter(self.edges).static_order()
            )
        except CycleError as error:
            cycle = reversed(error.args[1])
            path = " -> ".join(
                f"{facade.__module__}.{facade.__qualname__}" for facade in cycle
            )
            raise FastSproutError(
                f"Cyclic module dependencies: {path}"
            ) from error
