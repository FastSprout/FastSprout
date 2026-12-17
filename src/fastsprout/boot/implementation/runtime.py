"""Compose adapter selections into a shared module lifetime."""

import asyncio
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import AsyncExitStack, asynccontextmanager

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
from fastsprout.interfaces.common import ActionAdapterable, BoundAction
from fastsprout.interfaces.common.protocols.moduleable import (
    NamespaceModuleable,
    SelectedModule,
)
from fastsprout.modular import Facadeable, Moduleable
from fastsprout.modular.implementation.activation import (
    ensure_module_inactive,
    module_scope,
    open_facade,
)
from fastsprout.modular.implementation.exposure import public_actions
from fastsprout.modular.implementation.namespace import namespace_actions

from .discovery import ModuleGraph

__all__ = ["Boot"]

type ActionAdapter = (
    ActionAdapterable[SelectedModule]
    | ActionAdapterable[Moduleable[Facadeable, BaseSettings]]
)


class HostAccessError(FastSproutError, RuntimeError):
    """The host cannot provide the requested facade."""


class Host:
    def __init__(self) -> None:
        self.facades: dict[type[Facadeable], Facadeable] = {}
        self.namespaces: dict[str, tuple[BoundAction, ...]] = {}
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


async def run_adapter(
    adapter: Adapterable | ActionAdapter,
    host: Host,
    graph: ModuleGraphable,
) -> None:
    if isinstance(adapter, ActionAdapterable):
        await adapter.run_actions(bound_actions(adapter, host, graph))
    else:
        await adapter(host)


def bound_actions(
    adapter: ActionAdapter,
    host: Host,
    graph: ModuleGraphable,
) -> tuple[BoundAction, ...]:
    return tuple(
        action
        for module in adapter.modules
        for action in (
            host.namespaces[module.namespace]
            if isinstance(module, NamespaceModuleable)
            else public_actions(
                host.get(module.facade),
                module.facade,
                graph.distribution(module.facade),
            )
        )
    )


async def run_adapters(
    adapters: Sequence[Adapterable | ActionAdapter],
    host: Host,
    graph: ModuleGraphable,
) -> None:
    async with asyncio.TaskGroup() as group:
        pending = {
            group.create_task(run_adapter(adapter, host, graph))
            for adapter in adapters
        }
        while pending:
            done, pending = await asyncio.wait(
                pending, return_when=asyncio.FIRST_COMPLETED
            )
            for task in done:
                # TaskGroup ignores cancellation originating in a child.
                if task.cancelled():
                    await task


async def activate_namespaces(
    selected: Sequence[SelectedModule], host: Host, resources: AsyncExitStack
) -> None:
    namespaces: dict[str, NamespaceModuleable] = {}
    for module in selected:
        if isinstance(module, NamespaceModuleable):
            previous = namespaces.setdefault(module.namespace, module)
            if previous is not module:
                raise FastSproutError(
                    f"Conflicting declarations for {module.namespace}"
                )
    for name, module in namespaces.items():
        injector = DependencyInjector()
        async with module_scope(
            module.settings,
            module.configure,
            injector,
            resources,
            suppress_errors=False,
        ) as provider:
            host.namespaces[name] = await namespace_actions(
                name, injector, provider
            )


@asynccontextmanager
async def activate_modules(
    adapters: Sequence[Adapterable | ActionAdapter],
) -> AsyncIterator[tuple[Host, ModuleGraphable]]:
    host = Host()
    selected = tuple(
        module for adapter in adapters for module in adapter.modules
    )
    graph: ModuleGraphable = ModuleGraph(
        tuple(
            module
            for module in selected
            if not isinstance(module, NamespaceModuleable)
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
            await activate_namespaces(selected, host, resources)
            host.active = True
            with (
                separate_invocations(),
                dependency_bindings(None),
                separate_providers(),
            ):
                yield host, graph
        finally:
            host.active = False


class Boot:
    """Run adapters over one activation of each selected module."""

    def __init__(self, *adapters: Adapterable | ActionAdapter) -> None:
        self.adapters: Sequence[Adapterable | ActionAdapter] = adapters

    async def run(self) -> None:
        async with activate_modules(self.adapters) as (host, graph):
            await run_adapters(self.adapters, host, graph)

    @asynccontextmanager
    async def action_scope(
        self, adapter: ActionAdapter, /
    ) -> AsyncIterator[tuple[BoundAction, ...]]:
        """Keep a single adapter's modules active in an external server's lifespan."""
        if len(self.adapters) != 1 or self.adapters[0] is not adapter:
            raise FastSproutError(
                "An external server needs its own Boot(adapter)"
            )
        async with activate_modules(self.adapters) as (host, graph):
            yield bound_actions(adapter, host, graph)
