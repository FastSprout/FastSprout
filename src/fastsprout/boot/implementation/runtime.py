"""Compose adapter selections into a shared module lifetime."""

import asyncio
import sys
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import AsyncExitStack, asynccontextmanager

import typer

from fastsprout.boot.protocols import Adapterable
from fastsprout.boot.protocols.compositionable import ModuleGraphable
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends.bindings import dependency_bindings
from fastsprout.core.depends.providers import ModuleProvider, separate_providers
from fastsprout.core.depends.scope import separate_invocations
from fastsprout.interfaces.common import ActionAdapterable, BoundAction
from fastsprout.interfaces.common.implementation.selection import check_terminal
from fastsprout.interfaces.common.implementation.views import ViewActions
from fastsprout.interfaces.common.protocols.moduleable import (
    NamespaceModuleable,
    SelectedModule,
)
from fastsprout.interfaces.common.protocols.viewable import ViewAdapterable
from fastsprout.interfaces.common.terminal import CLIUsageError
from fastsprout.modular import Facadeable
from fastsprout.modular.implementation.activation import (
    ensure_module_inactive,
    module_scope,
    open_facade,
)
from fastsprout.modular.implementation.exposure import (
    native_members,
    public_actions,
)
from fastsprout.modular.implementation.namespace import (
    facade_namespace_actions,
    namespace_actions,
)

from .discovery import ModuleGraph
from .host import Host
from .selection import ActionAdapter, Declaration, Interface, select_interfaces

__all__ = ["Boot", "selected_namespaces"]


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
    module: Declaration,
    host: Host,
    resources: AsyncExitStack,
    dependencies: set[type[Facadeable]],
    undeclared: set[type[Facadeable]],
    graph: ModuleGraphable,
    selected: bool,
) -> None:
    injector = DependencyInjector()
    for facade in undeclared:
        injector.dependency_providers[facade] = undeclared_provider(
            module.facade, facade
        )
    for facade in dependencies:
        injector.dependency_providers[facade] = provider(host.resolve(facade))

    async def on_ready(facade: Facadeable, owner: ModuleProvider) -> None:
        if not selected:
            return
        distribution = graph.distribution(module.facade)
        public = tuple(public_actions(facade, module.facade, distribution))
        private = await facade_namespace_actions(
            module.facade,
            public,
            injector,
            owner,
            distribution,
            tuple(item.facade for item in graph.order()),
        )
        host.public[module.facade] = public
        host.register_actions(module.facade, (*public, *private))

    public = await open_facade(
        module, injector, resources, suppress_errors=False, on_ready=on_ready
    )
    host.register(module.facade, public)


async def run_adapter(
    adapter: Adapterable | ActionAdapter,
    host: Host,
) -> None:
    if isinstance(adapter, ActionAdapterable):
        await adapter.run_actions(bound_actions(adapter, host))
    else:
        await adapter(host)


def bound_actions(
    adapter: ActionAdapter,
    host: Host,
) -> tuple[BoundAction, ...]:
    viewing = isinstance(adapter, ViewAdapterable) and adapter.view is not None
    by_facade = host.public if viewing else host.actions
    actions = tuple(
        action
        for module in adapter.modules
        for action in (
            host.namespaces[module.namespace]
            if isinstance(module, NamespaceModuleable)
            else by_facade[module.facade]
        )
    )
    if not viewing:
        return actions
    facades = {
        m.facade: host.get(m.facade)
        for m in adapter.modules
        if not isinstance(m, NamespaceModuleable)
    }
    return ViewActions(actions, facades, native_members)


async def run_adapters(
    adapters: Sequence[Adapterable | ActionAdapter],
    host: Host,
) -> None:
    async with asyncio.TaskGroup() as group:
        pending = {
            group.create_task(run_adapter(adapter, host))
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


def selected_namespaces(
    selected: Sequence[SelectedModule],
) -> dict[str, NamespaceModuleable]:
    namespaces: dict[str, NamespaceModuleable] = {}
    for module in selected:
        if isinstance(module, NamespaceModuleable):
            previous = namespaces.setdefault(module.namespace, module)
            if previous is not module:
                raise FastSproutError(
                    f"Conflicting declarations for {module.namespace}"
                )
            if any(
                other.startswith(f"{module.namespace}.")
                or module.namespace.startswith(f"{other}.")
                for other in namespaces
            ):
                raise FastSproutError(
                    f"Overlapping module namespaces: {module.namespace}"
                )
    return namespaces


async def activate_namespaces(
    selected: Sequence[SelectedModule],
    host: Host,
    resources: AsyncExitStack,
    facade_namespaces: frozenset[str],
) -> None:
    for name, module in selected_namespaces(selected).items():
        injector = DependencyInjector()
        async with module_scope(
            module.settings,
            module.configure,
            injector,
            resources,
            suppress_errors=False,
        ) as provider:
            host.namespaces[name] = await namespace_actions(
                name,
                injector,
                provider,
                selected_module=module,
                facade_namespaces=facade_namespaces,
            )


@asynccontextmanager
async def activate_modules(
    adapters: Sequence[Adapterable | ActionAdapter],
    internal: Sequence[Declaration],
) -> AsyncIterator[Host]:
    host = Host()
    selected = tuple(
        module for adapter in adapters for module in adapter.modules
    )
    action_modules = tuple(
        module
        for adapter in adapters
        if isinstance(adapter, ActionAdapterable)
        for module in adapter.modules
    )
    roots = tuple(m for m in selected if not isinstance(m, NamespaceModuleable))
    graph: ModuleGraphable = ModuleGraph(roots, internal)
    modules = graph.order()
    for module in modules:
        ensure_module_inactive(module.facade)
    async with AsyncExitStack() as resources:
        resources.callback(host.facades.clear)
        resources.callback(host.actions.clear)
        resources.callback(host.public.clear)
        try:
            for module in modules:
                await activate(
                    module,
                    host,
                    resources,
                    graph.dependencies(module.facade),
                    graph.undeclared(module.facade),
                    graph,
                    any(item is module for item in action_modules),
                )
            facades = frozenset(module.facade.__module__ for module in modules)
            await activate_namespaces(selected, host, resources, facades)
            host.active = True
            with (
                separate_invocations(),
                dependency_bindings(None),
                separate_providers(),
            ):
                yield host
        finally:
            host.active = False


class Boot:
    """Run adapters over one activation of each selected module."""

    def __init__(
        self,
        *adapters: Interface,
        modules: Sequence[Declaration] = (),
    ) -> None:
        check_terminal(adapters)
        self.modules: tuple[Declaration, ...] = tuple(modules)
        self.adapters: Sequence[Interface] = adapters

    def launch(self) -> None:
        """Run this Boot as a synchronous console script."""
        try:
            asyncio.run(self.run())
        except* CLIUsageError as errors:
            for error in errors.exceptions:
                typer.echo(f"Error: {error}", err=True)
            sys.exit(2)

    async def run(self) -> None:
        selected = select_interfaces(self.adapters)
        async with activate_modules(selected, self.modules) as host:
            await run_adapters(selected, host)

    @asynccontextmanager
    async def action_scope(
        self, adapter: ActionAdapter, /
    ) -> AsyncIterator[tuple[BoundAction, ...]]:
        """Keep a single adapter's modules active in an external server's lifespan."""
        if len(self.adapters) != 1 or self.adapters[0] is not adapter:
            raise FastSproutError(
                "An external server needs its own Boot(adapter)"
            )
        async with activate_modules((adapter,), self.modules) as host:
            yield bound_actions(adapter, host)
