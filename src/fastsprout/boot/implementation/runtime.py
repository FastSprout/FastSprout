"""Compose adapter selections into a shared module lifetime."""

import asyncio
from collections.abc import Callable, Sequence
from contextlib import AsyncExitStack

from pydantic_settings import BaseSettings

from fastsprout.boot.protocols import (
    Adapterable,
    CompositionHostable,
)
from fastsprout.boot.protocols.compositionable import ModuleGraphable
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends.bindings import dependency_bindings
from fastsprout.core.depends.providers import separate_providers
from fastsprout.core.depends.scope import separate_invocations
from fastsprout.modular import Facadeable, Moduleable
from fastsprout.modular.implementation.activation import open_facade

from .discovery import ModuleGraph

__all__ = ["Boot"]


class Host:
    def __init__(self) -> None:
        self.facades: dict[type[Facadeable], Facadeable] = {}
        self.active = False

    def resolve[F: Facadeable](self, facade: type[F]) -> F:
        value = self.facades.get(facade)
        if not isinstance(value, facade):
            raise FastSproutError(
                f"Facade is not active: {facade.__qualname__}"
            )
        return value

    def register[F: Facadeable](self, facade: type[F], value: F) -> None:
        self.facades[facade] = value

    def get[F: Facadeable](self, facade: type[F]) -> F:
        if not self.active:
            raise FastSproutError(
                f"Facade is not active: {facade.__qualname__}"
            )
        return self.resolve(facade)


def provider[F](facade: F) -> Callable[[], F]:
    def provide() -> F:
        return facade

    return provide


async def activate(
    module: Moduleable[Facadeable, BaseSettings],
    host: CompositionHostable,
    resources: AsyncExitStack,
    dependencies: set[type[Facadeable]],
) -> None:
    injector = DependencyInjector()
    for facade in dependencies:
        injector.dependency_providers[facade] = provider(host.resolve(facade))
    public = await open_facade(
        module, injector, resources, suppress_errors=False
    )
    host.register(module.facade, public)


class Boot:
    """Run adapters over one activation of each selected module."""

    def __init__(self, *adapters: Adapterable) -> None:
        self.adapters: Sequence[Adapterable] = adapters

    async def run(self) -> None:
        host = Host()
        graph: ModuleGraphable = ModuleGraph(
            tuple(
                module
                for adapter in self.adapters
                for module in adapter.modules
            )
        )
        modules = graph.order()
        async with AsyncExitStack() as resources:
            try:
                for module in modules:
                    await activate(
                        module,
                        host,
                        resources,
                        graph.dependencies(module.facade),
                    )
                host.active = True
                with (
                    separate_invocations(),
                    dependency_bindings(None),
                    separate_providers(),
                ):
                    async with asyncio.TaskGroup() as group:
                        for adapter in self.adapters:
                            group.create_task(adapter(host))
            finally:
                host.active = False
