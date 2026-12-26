from collections.abc import Sequence
from typing import Annotated, Unpack, overload

from annotated_types import Ge

from fastsprout.core import (
    BaseSchema,
    Depends,
    Schema,
    Undefined,
    UndefinedType,
)
from fastsprout.core.depends import DependsClass
from fastsprout.core.exceptions import FastSproutTypeError
from fastsprout.data.consts import DEFAULT_ITERATION_CHUNK_SIZE
from fastsprout.data.entity import Entitieable
from fastsprout.data.router import DataR
from fastsprout.data.types import Valuable
from fastsprout.data.utils.iterable import check_chunk_size

from ...simple_service import Service
from ..protocols import DataSable
from ..protocols.joinable import Joinable
from ..protocols.owners import ConfiguredCreateOwnable
from ..protocols.typevars import C, E, P, R, ServiceCreateSetting, U
from ..types import (
    ConfigEntity,
    ConfigRead,
    DataSConfiguration,
    DataSCreateConfiguration,
    DataSCreatePatchConfiguration,
    DataSOperation,
    DataSOptionParameters,
    DataSPatchConfiguration,
    OptionCreate,
    OptionPatch,
    OptionUpdate,
    Page,
    SchemaSetting,
    check_dependencies,
    check_page,
)
from . import configuration
from .commands import (
    bulk_create,
    bulk_delete,
    bulk_patch,
    bulk_update,
    bulk_upsert,
    create_entity,
    delete,
    delete_by_query,
    patch,
    update,
    update_by_query,
    upsert,
)
from .listing import apply_filters, list
from .queries import (
    count,
    exists,
    find_all,
    find_exactly_one,
    find_first,
    get,
    stream,
)
from .selection import join, map
from .update_configuration import DataSUpdateConfiguration

__all__ = ["DataS"]


class DataS(Service, DataSable[E, R, C, U, P, ServiceCreateSetting]):
    """CRUD actions using the entity or explicitly configured schemas."""

    operations: frozenset[DataSOperation] = configuration.DATAS_OPERATIONS
    config: DataSConfiguration[E, R] = DataSConfiguration()
    joins: tuple[Joinable[E], ...] = ()
    chunk_size: Annotated[int, Ge(1)] = DEFAULT_ITERATION_CHUNK_SIZE
    entity: type[E]
    filter_schema: type[BaseSchema] | None = None
    apply_filters = apply_filters
    page_schema: type[Page[R]] = Page
    entity_type: type[E]
    read_schema: type[R]
    create_schema: type[C]
    update_schema: type[U]
    patch_schema: type[P]

    @staticmethod
    @overload
    def options(
        *,
        joins: tuple[Joinable[ConfigEntity], ...] | None = None,
        page: type[Page[ConfigRead]] | None = None,
        read_schema: SchemaSetting[ConfigRead] = Undefined,
        update_schema: type[OptionUpdate],
        create_schema: type[OptionCreate] | UndefinedType | None = Undefined,
        patch_schema: type[OptionPatch] | UndefinedType | None = Undefined,
        dependencies: Sequence[DependsClass] | None = None,
        operations: frozenset[DataSOperation] | None = None,
        chunk_size: Annotated[int, Ge(1)] | None = None,
    ) -> DataSUpdateConfiguration[
        ConfigEntity, ConfigRead, OptionCreate, OptionUpdate, OptionPatch
    ]: ...

    @staticmethod
    @overload
    def options[
        Source: Entitieable,
        Read: Valuable | Entitieable,
        Create: Schema | Entitieable,
        Patch: Schema | Entitieable,
    ](
        *,
        update_schema: UndefinedType | None = Undefined,
        create_schema: type[Create],
        patch_schema: type[Patch],
        **options: Unpack[DataSOptionParameters[Source, Read]],
    ) -> DataSCreatePatchConfiguration[Source, Read, Create, Patch]: ...

    @staticmethod
    @overload
    def options[
        Source: Entitieable,
        Read: Valuable | Entitieable,
        Create: Schema | Entitieable,
    ](
        *,
        update_schema: UndefinedType | None = Undefined,
        create_schema: type[Create],
        patch_schema: UndefinedType | None = Undefined,
        **options: Unpack[DataSOptionParameters[Source, Read]],
    ) -> DataSCreateConfiguration[Source, Read, Create]: ...

    @staticmethod
    @overload
    def options[
        Source: Entitieable,
        Read: Valuable | Entitieable,
        Patch: Schema | Entitieable,
    ](
        *,
        update_schema: UndefinedType | None = Undefined,
        create_schema: UndefinedType | None = Undefined,
        patch_schema: type[Patch],
        **options: Unpack[DataSOptionParameters[Source, Read]],
    ) -> DataSPatchConfiguration[Source, Read, Patch]: ...

    @staticmethod
    @overload
    def options[Source: Entitieable, Read: Valuable | Entitieable](
        *,
        update_schema: UndefinedType | None = Undefined,
        create_schema: UndefinedType | None = Undefined,
        patch_schema: UndefinedType | None = Undefined,
        **options: Unpack[DataSOptionParameters[Source, Read]],
    ) -> DataSConfiguration[Source, Read]: ...

    @staticmethod
    def options[Source: Entitieable, Read: Valuable | Entitieable](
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
        return configuration.configure_options(
            create_schema=create_schema,
            update_schema=update_schema,
            patch_schema=patch_schema,
            dependencies=dependencies,
            operations=operations,
            chunk_size=chunk_size,
            joins=joins,
            page=page,
            read_schema=read_schema,
        )

    @overload
    def __init__(
        self,
        entity: type[E] | None = None,
        *,
        read: SchemaSetting[R] = Undefined,
        create: type[C] | ServiceCreateSetting,
        update: SchemaSetting[U] = Undefined,
        patch: SchemaSetting[P] = Undefined,
        page: type[Page[R]] | None = None,
        dependencies: Sequence[DependsClass] | None = None,
        operations: frozenset[DataSOperation] | None = None,
        chunk_size: Annotated[int, Ge(1)] | None = None,
    ) -> None: ...

    @overload
    def __init__(
        self,
        entity: type[E] | None = None,
        *,
        read: SchemaSetting[R] = Undefined,
        create: type[C] | UndefinedType = Undefined,
        update: SchemaSetting[U] = Undefined,
        patch: SchemaSetting[P] = Undefined,
        page: type[Page[R]] | None = None,
        dependencies: Sequence[DependsClass] | None = None,
        operations: frozenset[DataSOperation] | None = None,
        chunk_size: Annotated[int, Ge(1)] | None = None,
    ) -> None: ...

    def __init__(
        self,
        entity: type[E] | None = None,
        *,
        read: SchemaSetting[R] = Undefined,
        create: SchemaSetting[C] = Undefined,
        update: SchemaSetting[U] = Undefined,
        patch: SchemaSetting[P] = Undefined,
        page: type[Page[R]] | None = None,
        dependencies: Sequence[DependsClass] | None = None,
        operations: frozenset[DataSOperation] | None = None,
        chunk_size: Annotated[int, Ge(1)] | None = None,
    ) -> None:
        if dependencies is None:
            dependencies = self.config.dependencies
        if chunk_size is None:
            chunk_size = self.config.chunk_size
        super().__init__(dependencies=dependencies)
        check_dependencies(self.dependencies)
        if chunk_size is not None:
            self.chunk_size = chunk_size
        check_chunk_size(self.chunk_size)
        self.entity = self.source(entity)
        page = page if page is not None else self.config.page
        if page is not None:
            self.page_schema = page
        check_page(self.page_schema)
        configuration.configure_service(
            self, read, create, update, patch, operations
        )

    def source(self, entity: type[E] | None) -> type[E]:
        if entity is None and not hasattr(self, configuration.ENTITY_ATTRIBUTE):
            raise FastSproutTypeError("Pass an entity or use DataS[Entity]")
        return self.entity_type if entity is None else entity

    def __init_subclass__(cls) -> None:
        super().__init_subclass__()
        configuration.inherit_entity(cls, DataS)

    @overload
    async def create[Configured: Schema | Entitieable](
        self: ConfiguredCreateOwnable[E, R, Configured],
        entity: E | Configured,
        datar: DataR = Depends(),
    ) -> R: ...

    @overload
    async def create(
        self: "DataS[E, R, C, U, P, UndefinedType]",
        entity: E | C,
        datar: DataR = Depends(),
    ) -> R: ...

    async def create[Configured: Schema | Entitieable](
        self: "ConfiguredCreateOwnable[E, R, Configured] | DataS[E, R, C, U, P, UndefinedType]",
        entity: E | C | Configured,
        datar: DataR = Depends(),
    ) -> R:
        return await create_entity(self, self.create_schema, entity, datar)

    update = update
    patch = patch
    delete = delete
    upsert = upsert
    delete_by_query = delete_by_query
    update_by_query = update_by_query
    bulk_delete = bulk_delete
    get = get
    exists = exists
    count = count
    list = list
    find_first = find_first
    find_exactly_one = find_exactly_one
    find_all = find_all
    stream = stream
    map = map
    join = join
    bulk_create = bulk_create
    bulk_update = bulk_update
    bulk_patch = bulk_patch
    bulk_upsert = bulk_upsert
