"""Typed configuration for update operations."""

from typing import Generic, Never

from typing_extensions import TypeVar

from fastsprout.core import Schema, dataclass
from fastsprout.core.exceptions import FastSproutAttributeError
from fastsprout.core.fields.visibility import EntityVisibility
from fastsprout.data.entity import Entitieable
from fastsprout.data.types import Valuable

from ..types import DataSConfiguration

__all__ = ["DataSUpdateConfiguration"]

Source = TypeVar("Source", bound=Entitieable)
Read = TypeVar("Read", bound=Valuable | Entitieable, default=Source)

Create = TypeVar(
    "Create", bound=Schema | EntityVisibility, default=Never, covariant=True
)
Update = TypeVar(
    "Update",
    bound=Schema | EntityVisibility,
    default=Source,
    covariant=True,
)
Patch = TypeVar(
    "Patch", bound=Schema | EntityVisibility, default=Never, covariant=True
)


@dataclass(frozen=True, kw_only=True)
class DataSUpdateConfiguration(
    DataSConfiguration[Source, Read],
    Generic[Source, Read, Create, Update, Patch],
):
    create_option: type[Create] | None
    update_type: type[Update]
    patch_option: type[Patch] | None

    @property
    def create_type(self) -> type[Create]:
        if self.create_option is None:
            raise FastSproutAttributeError("No create schema configured")
        return self.create_option

    @property
    def patch_type(self) -> type[Patch]:
        if self.patch_option is None:
            raise FastSproutAttributeError("No patch schema configured")
        return self.patch_option
