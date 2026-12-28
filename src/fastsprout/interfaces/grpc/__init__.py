"""Declare GRPC bindings on FastSprout actions and services."""

from importlib import import_module
from sys import modules
from typing import TYPE_CHECKING, NamedTuple

from ..common.decorator import ActionBinding


class ProtoField(NamedTuple):
    """Preserve the field number and wire declaration of an imported schema."""

    number: int
    wire: str


grpc: ActionBinding = ActionBinding()

__all__ = ["GRPC", "ProtoField", "generate_schemas", "grpc"]

if TYPE_CHECKING:
    from .implementation import GRPC
    from .implementation.importer import generate_schemas
else:

    def __getattr__(name: str) -> object:
        if name in {"GRPC", "generate_schemas"}:
            # Passive declarations must work without the optional GRPC SDK.
            # pylint: disable-next=lazy-import
            return getattr(import_module(".implementation", __name__), name)
        return object.__getattribute__(modules[__name__], name)
