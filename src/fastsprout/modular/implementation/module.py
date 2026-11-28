"""Declare a module's public facade and settings."""

from collections.abc import Callable
from contextlib import AsyncExitStack
from contextvars import ContextVar
from types import TracebackType
from typing import Generic

from pydantic_settings import BaseSettings
from typing_extensions import TypeVar

from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.core.depends import DependsClass
from fastsprout.core.depends.scope import dependency_resources, invocation_scope

from ..protocols import Facadeable

__all__ = ["Module"]

FacadeT = TypeVar("FacadeT", bound=Facadeable)
SettingsT = TypeVar("SettingsT", bound=BaseSettings, default=BaseSettings)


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
            with invocation_scope(isolate=True):
                token = dependency_resources.set(resources)
                try:
                    settings = self.settings
                    if settings is not None:
                        injector.dependency_providers[type(settings)] = lambda: (
                            settings
                        )
                    if self.configure is not None:
                        self.configure(injector)
                    facade = await injector.aresolve(
                        DependsClass(self.facade), self.facade
                    )
                finally:
                    dependency_resources.reset(token)
            if not isinstance(facade, self.facade):
                raise FastSproutError(
                    f"Module provider for {self.facade.__qualname__} "
                    f"returned {type(facade).__qualname__}"
                )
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
            raise RuntimeError("Module is not active in this context")
        self.activations.set(activations[:-1])
        return await activations[-1].__aexit__(exc_type, exc, traceback)

    def __help__(self) -> str:
        """Read the declared public contract without activating the module."""
        return self.facade.__help__()
