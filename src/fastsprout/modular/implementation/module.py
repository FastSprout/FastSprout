"""Declare a module's public facade and settings."""

from collections.abc import Callable
from contextlib import AsyncExitStack
from contextvars import ContextVar
from sys import modules
from types import TracebackType
from typing import Generic

from pydantic_settings import BaseSettings
from typing_extensions import TypeVar

from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.interfaces.common.implementation.help import HelpText
from fastsprout.interfaces.common.protocols.helpable import Helpable

from ..protocols import Facadeable
from .activation import open_facade

__all__ = ["Module"]

FacadeT = TypeVar("FacadeT", bound=Facadeable)
SettingsT = TypeVar(
    "SettingsT", bound=BaseSettings | type[BaseSettings], default=BaseSettings
)


class InactiveModuleError(FastSproutError, RuntimeError):
    """The module is not active in this context."""


class NamespaceModule[SettingsT: BaseSettings | type[BaseSettings]]:
    __doc__ = HelpText("Run interface declarations owned by a Python module.")

    def __init__(
        self,
        namespace: str,
        settings: SettingsT | None,
        configure: Callable[[DependencyInjector], None] | None,
    ) -> None:
        self.namespace = namespace
        self.settings = settings
        self.configure = configure

    def __help__(self) -> str:
        namespace = modules.get(self.namespace)
        if namespace is None:
            return self.namespace
        if isinstance(namespace, Helpable):
            return namespace.__help__()
        return namespace.__doc__ or self.namespace


class Module(Generic[FacadeT, SettingsT]):
    __doc__ = HelpText("Declare and open a module's local facade.")

    def __init__(
        self,
        facade: type[FacadeT],
        settings: SettingsT | None = None,
        *,
        configure: Callable[[DependencyInjector], None] | None = None,
    ) -> None:
        self.facade = facade
        self.settings = settings
        self.configure = configure
        self.activations: ContextVar[list[AsyncExitStack] | None] = ContextVar(
            "fastsprout_module_activations", default=None
        )

    @staticmethod
    def from_namespace[S: BaseSettings | type[BaseSettings]](
        namespace: str,
        settings: S | None = None,
        *,
        configure: Callable[[DependencyInjector], None] | None = None,
    ) -> NamespaceModule[S]:
        """Run interface declarations owned by a Python module."""
        return NamespaceModule(namespace, settings, configure)

    async def __aenter__(self) -> FacadeT:
        injector = DependencyInjector()
        async with AsyncExitStack() as resources:
            facade = await open_facade(self, injector, resources)
            self.activations.set([resources.pop_all()])
        return facade

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool | None:
        activations = self.activations.get()
        if not activations:
            raise InactiveModuleError("Module is not active in this context")
        resources = activations.pop()
        self.activations.set(None)
        return await resources.__aexit__(exc_type, exc, traceback)

    def __help__(self) -> str:
        """Read the declared public contract without activating the module."""
        return self.facade.__help__()
