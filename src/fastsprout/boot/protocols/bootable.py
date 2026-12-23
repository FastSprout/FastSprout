"""Compose adapters and own their shared module lifetime."""

from typing import Protocol

from pydantic_settings import BaseSettings

from fastsprout.interfaces.common import ActionAdapterable
from fastsprout.modular import Facadeable, Moduleable

from .adapterable import Adapterable

__all__ = ["Bootable"]


class Bootable(Protocol):
    """Run configured adapters within one shared module lifetime."""

    def __init__(
        self,
        *adapters: Adapterable
        | ActionAdapterable[Moduleable[Facadeable, BaseSettings]],
    ) -> None: ...

    async def run(self) -> None:
        """Run the composition and clean up after completion or failure."""
        ...  # pragma: no cover
