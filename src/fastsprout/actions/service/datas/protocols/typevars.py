"""Type parameters shared by data service protocols."""

from typing_extensions import TypeVar

from fastsprout.core import Schema, UndefinedType
from fastsprout.data.entity import Entitieable
from fastsprout.data.types import Valuable

__all__ = [
    "C",
    "ConfiguredC",
    "ConfiguredP",
    "ConfiguredU",
    "CreateSetting",
    "E",
    "P",
    "R",
    "ServiceCreateSetting",
    "U",
]

E = TypeVar("E", bound=Entitieable)
R = TypeVar("R", bound=Valuable | Entitieable, default=E)
C = TypeVar("C", bound=Schema | Entitieable, default=E)
U = TypeVar("U", bound=Schema | Entitieable, default=E)
P = TypeVar("P", bound=Schema | Entitieable, default=E)
ConfiguredC = TypeVar("ConfiguredC", bound=Schema | Entitieable)
ConfiguredP = TypeVar("ConfiguredP", bound=Schema | Entitieable)
ConfiguredU = TypeVar("ConfiguredU", bound=Schema | Entitieable)
CreateSetting = TypeVar(
    "CreateSetting",
    bound=UndefinedType | None,
    default=UndefinedType,
    covariant=True,
)

ServiceCreateSetting = TypeVar(
    "ServiceCreateSetting", bound=UndefinedType | None, default=UndefinedType
)
