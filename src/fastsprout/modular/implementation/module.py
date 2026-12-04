"""Declare a module's public facade and settings."""

from collections.abc import Callable
from contextlib import AsyncExitStack
from contextvars import ContextVar
from types import TracebackType
from typing import Generic

from pydantic_settings import BaseSettings
from typing_extensions import TypeVar

from fastsprout.core import DependencyInjector, FastSproutError

from ..protocols import Facadeable
from .activation import open_facade

__all__ = ["Module"]

FacadeT = TypeVar("FacadeT", bound=Facadeable)
SettingsT = TypeVar("SettingsT", bound=BaseSettings, default=BaseSettings)


class InactiveModuleError(FastSproutError, RuntimeError):
    """The module is not active in this context."""


class Module(Generic[FacadeT, SettingsT]):
    """Declare and open a module's local facade."""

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
        self.activations: ContextVar[tuple[AsyncExitStack, ...]] = ContextVar(
            "fastsprout_module_activations", default=()
        )

    async def __aenter__(self) -> FacadeT:
        injector = DependencyInjector()
        async with AsyncExitStack() as resources:
            facade = await open_facade(self, injector, resources)
            self.activations.set((*self.activations.get(), resources.pop_all()))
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
        self.activations.set(activations[:-1])
        return await activations[-1].__aexit__(exc_type, exc, traceback)

    def __help__(self) -> str:
        """Read the declared public contract without activating the module."""
        return self.facade.__help__()
