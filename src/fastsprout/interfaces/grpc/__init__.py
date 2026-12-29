"""Declare GRPC bindings on FastSprout actions and services."""

from enum import IntEnum as ProtoEnum
from importlib import import_module
from sys import modules
from typing import TYPE_CHECKING, NamedTuple

from ..common.binding import attach_binding
from ..common.datas import ServiceBinding
from ..common.decorator import ActionBinding


class ProtoField(NamedTuple):
    """Preserve the field number and wire declaration of an imported schema."""

    number: int
    wire: str


class ProtoMethod(NamedTuple):
    package: str
    service: str
    method: str
    request: str
    response: str
    streaming: bool


class RPC(ActionBinding):
    def __init__(self, package: str, service: str, method: str) -> None:
        self.package = package
        self.service = service
        self.method = method

    def bind(self, target: object) -> object:
        return attach_binding(grpc.bind(target), self)


class GRPCDeclaration(ServiceBinding):
    @staticmethod
    def method(package: str, service: str, method: str) -> ActionBinding:
        """Keep the original RPC address when importing a service."""
        return RPC(package, service, method)


grpc: GRPCDeclaration = GRPCDeclaration()

__all__ = [
    "GRPC",
    "RPC",
    "ProtoEnum",
    "ProtoField",
    "ProtoMethod",
    "generate_schemas",
    "generate_service",
    "grpc",
]

if TYPE_CHECKING:
    from .implementation import GRPC
    from .implementation.importer import generate_schemas, generate_service
else:

    def __getattr__(name: str) -> object:
        if name in {"GRPC", "generate_schemas", "generate_service"}:
            # Passive declarations must work without the optional GRPC SDK.
            # pylint: disable-next=lazy-import
            return getattr(import_module(".implementation", __name__), name)
        return object.__getattribute__(modules[__name__], name)
