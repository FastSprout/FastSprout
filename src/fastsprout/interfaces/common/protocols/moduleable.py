"""Read a module declaration without depending on its implementation."""

from collections.abc import Callable
from typing import Protocol

from pydantic_settings import BaseSettings

from fastsprout.core import DependencyInjector

from .facadeable import Facadeable

__all__ = ["Moduleable"]


class Moduleable[F: Facadeable, S: BaseSettings](Protocol):
    @property
    def facade(self) -> type[F]: ...

    @property
    def settings(self) -> S | type[S] | None: ...

    @property
    def configure(self) -> Callable[[DependencyInjector], None] | None: ...

    def __help__(self) -> str: ...
