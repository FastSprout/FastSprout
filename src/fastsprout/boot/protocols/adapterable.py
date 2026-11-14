"""Select public modules and execute their application interface."""

from collections.abc import Sequence
from typing import Protocol

from pydantic_settings import BaseSettings

from fastsprout.modular import Facadeable, Moduleable

from .hostable import Hostable

__all__ = ["Adapterable"]


class Adapterable(Protocol):
    @property
    def modules(self) -> Sequence[Moduleable[Facadeable, BaseSettings]]: ...

    def include(
        self, *modules: Moduleable[Facadeable, BaseSettings]
    ) -> None: ...

    async def __call__(self, host: Hostable) -> None: ...
