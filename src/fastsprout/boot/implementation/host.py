"""Keep active facades and bound actions local to a single Boot run."""

from fastsprout.core import FastSproutError
from fastsprout.interfaces.common import BoundAction
from fastsprout.modular import Facadeable

__all__ = ["Host"]


class HostAccessError(FastSproutError, RuntimeError):
    """The host cannot provide the requested facade."""


class Host:
    def __init__(self) -> None:
        self.facades: dict[type[Facadeable], Facadeable] = {}
        self.actions: dict[type[Facadeable], tuple[BoundAction, ...]] = {}
        self.public: dict[type[Facadeable], tuple[BoundAction, ...]] = {}
        self.namespaces: dict[str, tuple[BoundAction, ...]] = {}
        self.active = False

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
