"""Read a module declaration without depending on its concrete class."""

from typing import Protocol

from pydantic_settings import BaseSettings

from .facadeable import Facadeable

__all__ = ["Moduleable"]


class Moduleable[F: Facadeable, S: BaseSettings](Protocol):
    @property
    def facade(self) -> type[F]: ...

    @property
    def settings(self) -> S | None: ...

    def __help__(self) -> str: ...
