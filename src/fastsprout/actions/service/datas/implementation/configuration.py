"""Configure CRUD schemas and enabled operations."""

import inspect
from collections.abc import Callable, Sequence
from functools import wraps
from typing import (
    TYPE_CHECKING,
    Annotated,
    TypedDict,
    cast,
    get_args,
    get_origin,
)

from annotated_types import Ge

from fastsprout.core import IdentificatorType, Schema, Undefined, UndefinedType
from fastsprout.core.depends import DependsClass
from fastsprout.core.exceptions import (
    FastSproutAttributeError,
    FastSproutTypeError,
)
from fastsprout.core.fields.visibility import EntityVisibility
from fastsprout.data.entity import Entitieable
from fastsprout.data.types import Valuable

from ..protocols.joinable import Joinable
from ..schemas import configure_schemas, read_source
from ..types import (
    DATAS_OPERATIONS,
    DataSConfiguration,
    DataSCreateConfiguration,
    DataSCreatePatchConfiguration,
    DataSOperation,
    DataSPatchConfiguration,
    Page,
    SchemaSetting,
    check_joins,
    check_operations,
    check_schema,
)
from .update_configuration import DataSUpdateConfiguration

if TYPE_CHECKING:
    from .service import DataS

__all__ = [
    "DATAS_OPERATIONS",
    "ENTITY_ATTRIBUTE",
    "configure_options",
    "configure_service",
    "inherit_entity",
]

ENTITY_ATTRIBUTE = "entity_type"


class DataSOptionValues[Source: Entitieable, Read: Valuable | Entitieable](
    TypedDict
):
    dependencies: Sequence[DependsClass] | None
    operations: frozenset[DataSOperation] | None
    chunk_size: int | None
    joins: tuple[Joinable[Source], ...] | None
    page: type[Page[Read]] | None
    read_schema: SchemaSetting[Read]
    create_schema: SchemaSetting[Schema | EntityVisibility]
    update_schema: SchemaSetting[Schema | EntityVisibility]
    patch_schema: SchemaSetting[Schema | Entitieable[IdentificatorType, object]]


def configure_options[Source: Entitieable, Read: Valuable | Entitieable](
    *,
    create_schema: SchemaSetting[object] = Undefined,
    update_schema: SchemaSetting[object] = Undefined,
    patch_schema: SchemaSetting[object] = Undefined,
    dependencies: Sequence[DependsClass] | None = None,
    operations: frozenset[DataSOperation] | None = None,
    chunk_size: Annotated[int, Ge(1)] | None = None,
    joins: tuple[Joinable[Source], ...] | None = None,
    page: type[Page[Read]] | None = None,
    read_schema: SchemaSetting[Read] = Undefined,
) -> DataSConfiguration[Source, Read]:
    selected_create = checked_schema("create_schema", create_schema)
    selected_update = checked_schema("update_schema", update_schema)
    values: DataSOptionValues[Source, Read] = {
        "dependencies": dependencies,
        "operations": operations,
        "chunk_size": chunk_size,
        "joins": joins,
        "page": page,
        "read_schema": read_schema,
        "create_schema": selected_create,
        "update_schema": selected_update,
        "patch_schema": cast(
            "SchemaSetting[Schema | Entitieable[IdentificatorType, object]]",
            patch_schema,
        ),
    }
    check_schema("patch_schema", patch_schema)
    update_type = schema_type(selected_update)
    if update_type is not None:
        return DataSUpdateConfiguration[
            Source,
            Read,
            Schema | EntityVisibility,
            Schema | EntityVisibility,
            Schema | EntityVisibility,
        ](
            **values,
            create_option=schema_type(selected_create),
            update_type=update_type,
            patch_option=schema_type(patch_schema),
        )
    if isinstance(selected_create, type) and issubclass(
        selected_create, (Schema, Entitieable)
    ):
        if isinstance(patch_schema, type) and issubclass(
            patch_schema, (Schema, Entitieable)
        ):
            return DataSCreatePatchConfiguration(
                **values, create_type=selected_create, patch_type=patch_schema
            )
        return DataSCreateConfiguration(**values, create_type=selected_create)
    if isinstance(patch_schema, type) and issubclass(
        patch_schema, (Schema, Entitieable)
    ):
        return DataSPatchConfiguration(**values, patch_type=patch_schema)
    return DataSConfiguration(**values)


def schema_type(
    schema: SchemaSetting[object],
) -> type[Schema | EntityVisibility] | None:
    if isinstance(schema, type):
        if issubclass(schema, Schema):
            return schema
        if issubclass(schema, Entitieable):
            return schema
    return None


def checked_schema(
    name: str, value: SchemaSetting[object]
) -> SchemaSetting[Schema | EntityVisibility]:
    if value is None or isinstance(value, UndefinedType):
        return value
    schema = schema_type(value)
    if schema is not None:
        return schema
    raise FastSproutTypeError(
        f"{name} must be a Schema or entity type; got {value!r}"
    )


def guard_action[**Args, Result](
    name: str,
    enabled: Callable[[], bool],
    handler: Callable[Args, Result],
) -> Callable[Args, Result]:
    @wraps(handler)
    def call(*args: Args.args, **kwargs: Args.kwargs) -> Result:
        if not enabled():
            raise FastSproutAttributeError(
                f"CRUD operation {name!r} is disabled"
            )
        return handler(*args, **kwargs)

    return call


def inherit_entity[T](target: type[T], source: type[T]) -> None:
    for base in target.__mro__:
        for original in vars(base).get("__orig_bases__", ()):
            if get_origin(original) is source:
                entity = get_args(original)[0]
                if inspect.isclass(entity):
                    setattr(target, ENTITY_ATTRIBUTE, entity)
                    return


def configure_service[
    E: Entitieable,
    R: Valuable | Entitieable,
    C: Schema | Entitieable,
    U: Schema | Entitieable,
    P: Schema | Entitieable,
    CreateSetting: UndefinedType | None,
](
    self: "DataS[E, R, C, U, P, CreateSetting]",
    read: SchemaSetting[R],
    create: SchemaSetting[C],
    update: SchemaSetting[U],
    patch: SchemaSetting[P],
    operations: frozenset[DataSOperation] | None,
) -> None:
    selected_create = (
        self.config.create_schema
        if isinstance(create, UndefinedType)
        else create
    )
    selected_update = (
        self.config.update_schema
        if isinstance(update, UndefinedType)
        else update
    )
    selected_patch = (
        self.config.patch_schema if isinstance(patch, UndefinedType) else patch
    )
    selected_read = (
        self.config.read_schema if isinstance(read, UndefinedType) else read
    )
    overrides: dict[
        str,
        SchemaSetting[R | C | U | P | Schema | EntityVisibility],
    ] = {
        "read_schema": selected_read,
        "create_schema": selected_create,
        "update_schema": selected_update,
        "patch_schema": selected_patch,
    }
    disabled = configure_schemas(self, self.entity, overrides)
    read_source(self.read_schema, self.entity)
    if self.config.joins is not None:
        self.joins = self.config.joins
    check_joins(self.joins)
    if operations is None:
        operations = self.config.operations
    operations = self.operations if operations is None else operations
    check_operations(operations)
    self.operations = operations - disabled
    for operation in DATAS_OPERATIONS:

        def enabled(operation: DataSOperation = operation) -> bool:
            return operation in self.operations and operation not in disabled

        handler = guard_action(operation, enabled, getattr(self, operation))
        setattr(self, operation, handler)
