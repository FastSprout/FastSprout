"""Configure CRUD schemas and enabled operations."""

import inspect
from collections.abc import Callable, Mapping, Sequence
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
from fastsprout.core.exceptions import FastSproutAttributeError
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
    create_schema: SchemaSetting[Schema | EntityVisibility]
    patch_schema: SchemaSetting[Schema | Entitieable[IdentificatorType, object]]


def configure_options[Source: Entitieable, Read: Valuable | Entitieable](
    *,
    create_schema: SchemaSetting[Schema | EntityVisibility] = Undefined,
    patch_schema: SchemaSetting[object] = Undefined,
    dependencies: Sequence[DependsClass] | None = None,
    operations: frozenset[DataSOperation] | None = None,
    chunk_size: Annotated[int, Ge(1)] | None = None,
    joins: tuple[Joinable[Source], ...] | None = None,
    page: type[Page[Read]] | None = None,
) -> DataSConfiguration[Source, Read]:
    values: DataSOptionValues[Source, Read] = {
        "dependencies": dependencies,
        "operations": operations,
        "chunk_size": chunk_size,
        "joins": joins,
        "page": page,
        "create_schema": create_schema,
        "patch_schema": cast(
            "SchemaSetting[Schema | Entitieable[IdentificatorType, object]]",
            patch_schema,
        ),
    }
    check_schema("patch_schema", patch_schema)
    if isinstance(create_schema, type) and issubclass(
        create_schema, (Schema, Entitieable)
    ):
        if isinstance(patch_schema, type) and issubclass(
            patch_schema, (Schema, Entitieable)
        ):
            return DataSCreatePatchConfiguration(
                **values, create_type=create_schema, patch_type=patch_schema
            )
        return DataSCreateConfiguration(**values, create_type=create_schema)
    if isinstance(patch_schema, type) and issubclass(
        patch_schema, (Schema, Entitieable)
    ):
        return DataSPatchConfiguration(**values, patch_type=patch_schema)
    return DataSConfiguration(**values)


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
    overrides: Mapping[
        str,
        SchemaSetting[R | C | U | P | Schema | EntityVisibility],
    ],
    operations: frozenset[DataSOperation] | None,
) -> None:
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
