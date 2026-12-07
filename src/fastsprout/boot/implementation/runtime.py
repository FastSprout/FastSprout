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
from fastsprout.modular.implementation.activation import (
    ensure_module_inactive,
    open_facade,
)

from .discovery import ModuleGraph

__all__ = ["Boot"]


class HostAccessError(FastSproutError, RuntimeError):
    """The host cannot provide the requested facade."""


class Host:
    def __init__(self) -> None:
        self.facades: dict[type[Facadeable], Facadeable] = {}
        self.active = False

    def resolve[F: Facadeable](self, facade: type[F]) -> F:
        value = self.facades.get(facade)
        if not isinstance(value, facade):
            raise HostAccessError(
                f"Facade is not active: {facade.__qualname__}"
            )
        return value

    def register[F: Facadeable](self, facade: type[F], value: F) -> None:
        self.facades[facade] = value

    def get[F: Facadeable](self, facade: type[F]) -> F:
        if not self.active:
            raise HostAccessError(
                f"Facade is not active: {facade.__qualname__}"
            )
        return self.resolve(facade)


def provider[F](facade: F) -> Callable[[], F]:
    def provide() -> F:
        return facade

    return provide


def undeclared_provider(
    consumer: type[Facadeable], dependency: type[Facadeable]
) -> Callable[[], Facadeable]:
    def reject() -> Facadeable:
        raise FastSproutError(
            f"Module {dependency.__module__}.{dependency.__qualname__} is not a "
            f"declared dependency of {consumer.__module__}.{consumer.__qualname__} "
            "for this activation"
        )

    return reject


async def activate(
    module: Moduleable[Facadeable, BaseSettings],
    host: CompositionHostable,
    resources: AsyncExitStack,
    dependencies: set[type[Facadeable]],
    undeclared: set[type[Facadeable]],
) -> None:
    injector = DependencyInjector()
    for facade in undeclared:
        injector.dependency_providers[facade] = undeclared_provider(
            module.facade, facade
        )
    for facade in dependencies:
        injector.dependency_providers[facade] = provider(host.resolve(facade))
    public = await open_facade(
        module, injector, resources, suppress_errors=False
    )
    host.register(module.facade, public)


async def run_adapters(
    adapters: Sequence[Adapterable], host: CompositionHostable
) -> None:
    async with asyncio.TaskGroup() as group:
        pending = {group.create_task(adapter(host)) for adapter in adapters}
        while pending:
            done, pending = await asyncio.wait(
                pending, return_when=asyncio.FIRST_COMPLETED
            )
            for task in done:
                # TaskGroup ignores cancellation originating in a child.
                if task.cancelled():
                    await task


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
        for module in modules:
            ensure_module_inactive(module.facade)
        async with AsyncExitStack() as resources:
            resources.callback(host.facades.clear)
            try:
                for module in modules:
                    await activate(
                        module,
                        host,
                        resources,
                        graph.dependencies(module.facade),
                        graph.undeclared(module.facade),
                    )
                host.active = True
                with (
                    separate_invocations(),
                    dependency_bindings(None),
                    separate_providers(),
                ):
                    await run_adapters(self.adapters, host)
            finally:
                host.active = False
