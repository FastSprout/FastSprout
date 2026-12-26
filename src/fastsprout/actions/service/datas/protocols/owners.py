from typing import Annotated, Protocol

from annotated_types import Ge

from fastsprout.core import BaseSchema, IdentificatorType, Schema
from fastsprout.core.depends.invocation import DependencyOwnable
from fastsprout.core.fields.visibility import EntityVisibility
from fastsprout.data.capabilities.query import FieldPredicate
from fastsprout.data.entity import Entitieable

from ..types import Page

__all__ = [
    "ConfiguredCreateOwnable",
    "ConfiguredPatchOwnable",
    "ConfiguredUpdateOwnable",
    "CreateOwnable",
    "EntityOwnable",
    "PageOwnable",
    "PatchOwnable",
    "QueryOwnable",
    "UpdateOwnable",
]


class QueryOwnable[E, R](Protocol):
    entity: type[E]
    read_schema: type[R]


class PageOwnable[E, R](QueryOwnable[E, R], Protocol):
    page_schema: type[Page[R]]
    filter_schema: type[BaseSchema] | None

    def apply_filters(
        self: QueryOwnable[E, R], filters: BaseSchema
    ) -> tuple[FieldPredicate[E], ...]: ...


class EntityOwnable[E, R](QueryOwnable[E, R], DependencyOwnable, Protocol):
    chunk_size: Annotated[int, Ge(1)]


class CreateOwnable[E, R, C](EntityOwnable[E, R], Protocol):
    create_schema: type[C]


class CreateConfigurationable[C: Schema | Entitieable](Protocol):
    @property
    def create_type(self) -> type[C]: ...


class ConfiguredCreateOwnable[
    E,
    R,
    C: Schema | Entitieable,
](EntityOwnable[E, R], Protocol):
    @property
    def create_schema(self) -> type[Schema | EntityVisibility]: ...

    @property
    def config(self) -> CreateConfigurationable[C]: ...


class UpdateOwnable[E, R, U](EntityOwnable[E, R], Protocol):
    update_schema: type[U]


class UpdateConfigurationable[U: Schema | Entitieable](Protocol):
    @property
    def update_type(self) -> type[U]: ...


class ConfiguredUpdateOwnable[E, R, U: Schema | Entitieable](
    EntityOwnable[E, R], Protocol
):
    @property
    def update_schema(self) -> type[Schema | EntityVisibility]: ...

    @property
    def config(self) -> UpdateConfigurationable[U]: ...


class PatchOwnable[E, R, P](EntityOwnable[E, R], Protocol):
    patch_schema: type[P]


class PatchConfigurationable[P: Schema | Entitieable](Protocol):
    @property
    def patch_type(self) -> type[P]: ...


class ConfiguredPatchOwnable[
    E,
    R,
    P: Schema | Entitieable[IdentificatorType, object],
](EntityOwnable[E, R], Protocol):
    @property
    def patch_schema(
        self,
    ) -> type[Schema | Entitieable[IdentificatorType, object]]: ...

    @property
    def config(self) -> PatchConfigurationable[P]: ...
