"""Operation names, schema settings, and pagination."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, ClassVar, Generic, Literal

from pydantic import ConfigDict
from pydantic import Field as PydanticField
from typing_extensions import TypeVar

from fastsprout.core import BaseSchema, UndefinedType, dataclass
from fastsprout.core.depends import DependsClass
from fastsprout.data.entity import Entitieable
from fastsprout.data.types import Valuable
from fastsprout.data.utils.iterable import check_chunk_size

from .protocols.joinable import Joinable

__all__ = [
    "DataSConfiguration",
    "DataSOperation",
    "Page",
    "SchemaSetting",
    "WriteOperation",
]

type DataSOperation = Literal[
    "join",
    "map",
    "find_first",
    "find_exactly_one",
    "find_all",
    "stream",
    "get",
    "exists",
    "list",
    "count",
    "create",
    "update",
    "patch",
    "delete",
    "bulk_create",
    "upsert",
    "bulk_upsert",
    "update_by_query",
    "delete_by_query",
    "bulk_update",
    "bulk_patch",
    "bulk_delete",
]
type WriteOperation = Literal[
    "create",
    "update",
    "patch",
    "delete",
    "bulk_create",
    "upsert",
    "bulk_upsert",
    "update_by_query",
    "delete_by_query",
    "bulk_update",
    "bulk_patch",
    "bulk_delete",
]
type SchemaSetting[S] = type[S] | UndefinedType | None


# Keep the public pagination model name used in generated OpenAPI schemas.
# pylint: disable-next=schema-class-name
class Page[R](BaseSchema):
    # Build schemas when item types are concrete, not unresolved CRUD type variables.
    model_config: ClassVar[ConfigDict] = ConfigDict(defer_build=True)

    items: list[R]
    total: Annotated[int, PydanticField(ge=0)]
    offset: Annotated[int, PydanticField(ge=0)] = 0
    limit: Annotated[int | None, PydanticField(ge=0)] = None


ConfigEntity = TypeVar("ConfigEntity", bound=Entitieable)
ConfigRead = TypeVar(
    "ConfigRead", bound=Valuable | Entitieable, default=ConfigEntity
)


@dataclass(frozen=True, kw_only=True)
class DataSConfiguration(Generic[ConfigEntity, ConfigRead]):
    dependencies: Sequence[DependsClass] | None = None
    operations: frozenset[DataSOperation] | None = None
    chunk_size: int | None = None
    joins: tuple[Joinable[ConfigEntity], ...] | None = None
    page: type[Page[ConfigRead]] | None = None

    def __post_init__(self) -> None:
        if self.chunk_size is not None:
            check_chunk_size(self.chunk_size)
