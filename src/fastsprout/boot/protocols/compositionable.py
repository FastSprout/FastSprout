"""Structural contracts used to compose local module activations."""

from importlib.metadata import Distribution
from typing import Protocol

from pydantic_settings import BaseSettings

from fastsprout.modular import Facadeable, Moduleable

from .hostable import Hostable

__all__ = ["CompositionHostable", "ModuleGraphable"]


class CompositionHostable(Hostable, Protocol):
    def resolve[F: Facadeable](self, facade: type[F]) -> F: ...

    def register[F: Facadeable](self, facade: type[F], value: F) -> None: ...


class ModuleGraphable(Protocol):
    def distribution(self, facade: type[Facadeable]) -> Distribution | None: ...

    def order(
        self,
    ) -> tuple[Moduleable[Facadeable, BaseSettings], ...]: ...

    def dependencies(
        self, facade: type[Facadeable]
    ) -> set[type[Facadeable]]: ...

    def undeclared(self, facade: type[Facadeable]) -> set[type[Facadeable]]: ...
