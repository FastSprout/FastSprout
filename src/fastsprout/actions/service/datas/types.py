"""Operation names, schema settings, and pagination."""

from __future__ import annotations

from collections.abc import Sequence
from typing import (
    Annotated,
    ClassVar,
    Generic,
    Literal,
    Never,
    TypedDict,
    get_args,
)

from annotated_types import Ge
from pydantic import ConfigDict
from pydantic import Field as PydanticField
from typing_extensions import TypeVar

from fastsprout.core import (
    BaseSchema,
    IdentificatorType,
    Schema,
    Undefined,
    UndefinedType,
    dataclass,
)
from fastsprout.core.depends import DependsClass
from fastsprout.core.exceptions import (
    FastSproutTypeError,
)
from fastsprout.core.fields.visibility import EntityVisibility
from fastsprout.data.entity import Entitieable
from fastsprout.data.types import Valuable
from fastsprout.data.utils.iterable import check_chunk_size

from .protocols.joinable import Joinable

__all__ = [
    "DATAS_OPERATIONS",
    "ConfigEntity",
    "ConfigRead",
    "DataSConfiguration",
    "DataSCreateConfiguration",
    "DataSCreatePatchConfiguration",
    "DataSOperation",
    "DataSOptionParameters",
    "DataSPatchConfiguration",
    "OptionCreate",
    "OptionPatch",
    "OptionUpdate",
    "Page",
    "SchemaSetting",
    "WriteOperation",
    "check_dependencies",
    "check_joins",
    "check_operations",
    "check_page",
    "check_schema",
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

DATAS_OPERATIONS: frozenset[DataSOperation] = frozenset(
    get_args(DataSOperation.__value__)
)


def check_dependencies(dependencies: Sequence[DependsClass]) -> None:
    if not isinstance(dependencies, Sequence):
        raise FastSproutTypeError(
            "dependencies must be a sequence of Depends markers"
        )
    for dependency in dependencies:
        if not isinstance(dependency, DependsClass):
            raise FastSproutTypeError(
                f"dependencies must contain Depends markers; got {type(dependency).__name__}"
            )


def check_joins[E: Entitieable](joins: tuple[Joinable[E], ...]) -> None:
    if not isinstance(joins, Sequence) or isinstance(joins, (str, bytes)):
        raise FastSproutTypeError(
            "joins must be a sequence of Joinable objects"
        )
    for join in joins:
        if not isinstance(join, Joinable):
            raise FastSproutTypeError(
                f"joins must contain Joinable objects; got {type(join).__name__}"
            )


def check_operations(operations: frozenset[DataSOperation]) -> None:
    if not isinstance(operations, (set, frozenset)):
        raise FastSproutTypeError("operations must be a set of operation names")
    unknown = operations - DATAS_OPERATIONS
    if unknown:
        raise FastSproutTypeError(f"Unknown DataS operations: {unknown!r}")


# Keep the public pagination model name used in generated OpenAPI schemas.
# pylint: disable-next=schema-class-name
class Page[R](BaseSchema):
    # Build schemas when item types are concrete, not unresolved CRUD type variables.
    model_config: ClassVar[ConfigDict] = ConfigDict(defer_build=True)

    items: list[R]
    total: Annotated[int, PydanticField(ge=0)]
    offset: Annotated[int, PydanticField(ge=0)] = 0
    limit: Annotated[int | None, PydanticField(ge=0)] = None


def check_page[R](page: type[Page[R]]) -> None:
    if not isinstance(page, type) or not issubclass(page, Page):
        raise FastSproutTypeError(f"page must be a Page subclass; got {page!r}")


def check_schema(
    name: str,
    schema: SchemaSetting[object],
) -> None:
    if schema is None or isinstance(schema, UndefinedType):
        return
    if not isinstance(schema, type) or not issubclass(
        schema, (Schema, Entitieable)
    ):
        raise FastSproutTypeError(
            f"{name} must be a Schema or entity type; got {schema!r}"
        )


class DataSOptionParameters[Source: Entitieable, Read: Valuable | Entitieable](
    TypedDict, total=False
):
    dependencies: Sequence[DependsClass] | None
    operations: frozenset[DataSOperation] | None
    chunk_size: Annotated[int, Ge(1)] | None
    joins: tuple[Joinable[Source], ...] | None
    page: type[Page[Read]] | None
    read_schema: SchemaSetting[Read]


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
    read_schema: SchemaSetting[ConfigRead] = Undefined
    patch_schema: SchemaSetting[
        Schema | Entitieable[IdentificatorType, object]
    ] = Undefined
    create_schema: SchemaSetting[Schema | EntityVisibility] = Undefined
    update_schema: SchemaSetting[Schema | EntityVisibility] = Undefined

    def __post_init__(self) -> None:
        if self.dependencies is not None:
            check_dependencies(self.dependencies)
        if self.chunk_size is not None:
            check_chunk_size(self.chunk_size)
        if self.operations is not None:
            check_operations(self.operations)
        check_joins(self.joins if self.joins is not None else ())
        if self.page is not None:
            check_page(self.page)
        check_schema("read_schema", self.read_schema)
        check_schema("patch_schema", self.patch_schema)
        check_schema("create_schema", self.create_schema)
        check_schema("update_schema", self.update_schema)


ConfigPatch = TypeVar(
    "ConfigPatch",
    bound=Schema | Entitieable,
    default=ConfigEntity,
    covariant=True,
)


@dataclass(frozen=True, kw_only=True)
class DataSPatchConfiguration(
    DataSConfiguration[ConfigEntity, ConfigRead],
    Generic[ConfigEntity, ConfigRead, ConfigPatch],
):
    patch_type: type[ConfigPatch]


ConfigCreate = TypeVar(
    "ConfigCreate",
    bound=Schema | Entitieable,
    default=ConfigEntity,
    covariant=True,
)


@dataclass(frozen=True, kw_only=True)
class DataSCreateInfo[InfoCreate: Schema | Entitieable]:
    create_type: type[InfoCreate]


@dataclass(frozen=True, kw_only=True)
class DataSCreateConfiguration(
    DataSConfiguration[ConfigEntity, ConfigRead],
    DataSCreateInfo[ConfigCreate],
    Generic[ConfigEntity, ConfigRead, ConfigCreate],
): ...


@dataclass(frozen=True, kw_only=True)
class DataSCreatePatchConfiguration(
    DataSPatchConfiguration[ConfigEntity, ConfigRead, ConfigPatch],
    DataSCreateInfo[ConfigCreate],
    Generic[ConfigEntity, ConfigRead, ConfigCreate, ConfigPatch],
): ...


OptionCreate = TypeVar(
    "OptionCreate", bound=Schema | Entitieable, default=Never, covariant=True
)
OptionUpdate = TypeVar(
    "OptionUpdate",
    bound=Schema | Entitieable,
    default=ConfigEntity,
    covariant=True,
)
OptionPatch = TypeVar(
    "OptionPatch", bound=Schema | Entitieable, default=Never, covariant=True
)
