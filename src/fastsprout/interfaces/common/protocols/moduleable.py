"""Read a module declaration without depending on its implementation."""

from collections.abc import Callable
from typing import Protocol, runtime_checkable

from pydantic_settings import BaseSettings

from fastsprout.core import DependencyInjector

from .facadeable import Facadeable
from .helpable import Helpable

__all__ = ["Moduleable", "NamespaceModuleable", "SelectedModule", "module_key"]


class Moduleable[F: Facadeable, S: BaseSettings](Helpable, Protocol):
    @property
    def facade(self) -> type[F]: ...

    @property
    def settings(self) -> S | type[S] | None: ...

    @property
    def configure(self) -> Callable[[DependencyInjector], None] | None: ...


@runtime_checkable
class NamespaceModuleable(Protocol):
    @property
    def namespace(self) -> str: ...

    @property
    def settings(self) -> BaseSettings | type[BaseSettings] | None: ...

    @property
    def configure(self) -> Callable[[DependencyInjector], None] | None: ...


type SelectedModule = Moduleable[Facadeable, BaseSettings] | NamespaceModuleable


def module_key(module: SelectedModule) -> str | type[object]:
    return (
        module.namespace
        if isinstance(module, NamespaceModuleable)
        else module.facade
    )
