"""Keep active facades and bound actions local to a single Boot run."""

from contextlib import AsyncExitStack

from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.interfaces.common import BoundAction
from fastsprout.interfaces.common.implementation.views import ViewActions
from fastsprout.interfaces.common.protocols.messaging import Subscriptionable
from fastsprout.interfaces.common.protocols.moduleable import (
    NamespaceModuleable,
    SelectedModule,
)
from fastsprout.interfaces.common.protocols.viewable import ViewAdapterable
from fastsprout.modular import Facadeable
from fastsprout.modular.implementation.exposure import native_members

from .selection import ActionAdapter

__all__ = ["Host"]


class HostAccessError(FastSproutError, RuntimeError):
    """The host cannot provide the requested facade."""


class Host:
    def __init__(
        self,
        shared: tuple[SelectedModule, ...] = (),
        subscriptions: tuple[Subscriptionable, ...] = (),
    ) -> None:
        self.subscriptions = subscriptions
        self.shared = shared
        self.facades: dict[type[Facadeable], Facadeable] = {}
        self.actions: dict[type[Facadeable], tuple[BoundAction, ...]] = {}
        self.public: dict[type[Facadeable], tuple[BoundAction, ...]] = {}
        self.namespaces: dict[str, tuple[BoundAction, ...]] = {}
        self.active = False

    def injector(self) -> DependencyInjector:
        injector = DependencyInjector()
        for subscription in self.subscriptions:
            subscription.configure(injector)
        return injector

    async def subscribe(self, resources: AsyncExitStack) -> None:
        for subscription in self.subscriptions:
            await resources.enter_async_context(
                subscription.subscribe(self.bound_actions(subscription))
            )

    def resolve[F: Facadeable](self, facade: type[F]) -> F:
        value = self.facades.get(facade)
        if not isinstance(value, facade):
            raise HostAccessError(
                f"Facade is not active: {facade.__qualname__}"
            )
        return value

    def register[F: Facadeable](self, facade: type[F], value: F) -> None:
        self.facades[facade] = value

    def register_actions(
        self, facade: type[Facadeable], actions: tuple[BoundAction, ...]
    ) -> None:
        self.actions[facade] = actions

    def get[F: Facadeable](self, facade: type[F]) -> F:
        if not self.active:
            raise HostAccessError(
                f"Facade is not active: {facade.__qualname__}"
            )
        return self.resolve(facade)

    def bound_actions(
        self,
        adapter: ActionAdapter,
    ) -> tuple[BoundAction, ...]:
        modules = adapter.modules or self.shared
        viewing = (
            isinstance(adapter, ViewAdapterable) and adapter.view is not None
        )
        by_facade = self.public if viewing else self.actions
        actions = tuple(
            action
            for module in modules
            for action in (
                self.namespaces[module.namespace]
                if isinstance(module, NamespaceModuleable)
                else by_facade[module.facade]
            )
        )
        if not viewing:
            return actions
        facades = {
            m.facade: self.get(m.facade)
            for m in modules
            if not isinstance(m, NamespaceModuleable)
        }
        return ViewActions(actions, facades, native_members)
