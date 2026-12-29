"""Compose adapter selections into a shared module lifetime."""

import asyncio
import sys
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import AsyncExitStack, asynccontextmanager

import typer

from fastsprout.boot.protocols import Adapterable
from fastsprout.boot.protocols.compositionable import ModuleGraphable
from fastsprout.core import FastSproutError
from fastsprout.core.depends.bindings import dependency_bindings
from fastsprout.core.depends.providers import ModuleProvider, separate_providers
from fastsprout.core.depends.scope import separate_invocations
from fastsprout.interfaces.common import (
    ActionAdapterable,
    BoundAction,
    InterfaceGroupable,
)
from fastsprout.interfaces.common.implementation.selection import check_terminal
from fastsprout.interfaces.common.protocols.messaging import Subscriptionable
from fastsprout.interfaces.common.protocols.moduleable import (
    NamespaceModuleable,
    SelectedModule,
)
from fastsprout.interfaces.common.terminal import CLIUsageError
from fastsprout.modular import Facadeable
from fastsprout.modular.implementation.activation import (
    ensure_module_inactive,
    module_scope,
    open_facade,
)
from fastsprout.modular.implementation.exposure import public_actions
from fastsprout.modular.implementation.namespace import (
    facade_namespace_actions,
    namespace_actions,
)

from .discovery import ModuleGraph
from .host import Host
from .selection import ActionAdapter, Declaration, Interface, select_interfaces

__all__ = ["Boot", "activate_modules", "selected_namespaces"]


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
    injector = host.injector()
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
        await adapter.run_actions(host.bound_actions(adapter))
    else:
        await adapter(host)


async def run_adapters(
    adapters: Sequence[Adapterable | ActionAdapter],
    host: Host,
) -> None:
    foreground = [a for a in adapters if not isinstance(a, Subscriptionable)]
    async with asyncio.TaskGroup() as group:
        pending = {
            group.create_task(run_adapter(adapter, host))
            for adapter in foreground or adapters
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
        injector = host.injector()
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
    shared: tuple[SelectedModule, ...],
) -> AsyncIterator[Host]:
    subscriptions = tuple(
        a for a in adapters if isinstance(a, Subscriptionable)
    )
    host = Host(shared, subscriptions)
    selected = tuple(
        module for adapter in adapters for module in (adapter.modules or shared)
    )
    action_modules = tuple(
        module
        for adapter in adapters
        if isinstance(adapter, ActionAdapterable)
        for module in (adapter.modules or shared)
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
                async with AsyncExitStack() as subscriptions_stack:
                    await host.subscribe(subscriptions_stack)
                    yield host
        finally:
            host.active = False


class Boot:
    """Run adapters over one activation of each selected module."""

    def __init__(
        self,
        *adapters: Interface,
        modules: Sequence[SelectedModule] = (),
        internal: Sequence[Declaration] = (),
    ) -> None:
        check_terminal(adapters)
        self.modules: tuple[SelectedModule, ...] = ()
        self.internal: tuple[Declaration, ...] = tuple(internal)
        if adapters and all(
            isinstance(item, InterfaceGroupable) for item in adapters
        ):
            self.modules = tuple(modules)
        else:
            for module in modules:
                if isinstance(module, NamespaceModuleable):
                    raise FastSproutError(
                        "Use an interface group for shared namespaces"
                    )
                self.internal += (module,)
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
        async with activate_modules(
            selected, self.internal, self.modules
        ) as host:
            await run_adapters(selected, host)

    @asynccontextmanager
    async def action_scope(
        self, adapter: ActionAdapter, /
    ) -> AsyncIterator[tuple[BoundAction, ...]]:
        """Keep sibling interfaces and the worker in one module scope."""
        selected = select_interfaces(self.adapters)
        if not any(item is adapter for item in selected):
            raise FastSproutError(
                "An external server needs its own Boot(adapter)"
            )
        async with activate_modules(
            selected, self.internal, self.modules
        ) as host:
            actions = host.bound_actions(adapter)
            others = tuple(item for item in selected if item is not adapter)
            if not others:
                yield actions
                return
            async with asyncio.TaskGroup() as group:
                task = group.create_task(run_adapters(others, host))
                try:
                    yield actions
                finally:
                    task.cancel()
