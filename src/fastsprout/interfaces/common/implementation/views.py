"""Supply selected public facades to adapters that compose native views."""

from collections.abc import Callable, Iterable, Mapping

from ..declaration import BoundAction
from ..protocols.facadeable import Facadeable

__all__ = ["ViewActions"]


class ViewActions(tuple[BoundAction, ...]):
    def __new__(
        cls,
        actions: Iterable[BoundAction],
        facades: Mapping[type[Facadeable], Facadeable],
        members: Callable[[object], tuple[tuple[str, object], ...]],
    ) -> "ViewActions":
        result = super().__new__(cls, actions)
        result.facades = facades
        result.members = members
        return result

    facades: Mapping[type[Facadeable], Facadeable]
    members: Callable[[object], tuple[tuple[str, object], ...]]
