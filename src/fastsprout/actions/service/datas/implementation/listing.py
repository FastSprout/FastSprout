"""Apply the service filter schema before pagination and projection."""

from fastsprout.core import BaseSchema, Depends, Undefined, UndefinedType
from fastsprout.core.dto.conversion import project_read
from fastsprout.core.exceptions import FastSproutTypeError
from fastsprout.core.fields.conditions import Eq
from fastsprout.data.capabilities.query import BaseQuery, FieldPredicate
from fastsprout.data.entity import Entitieable
from fastsprout.data.router import DataR
from fastsprout.data.types import Valuable

from ..protocols.owners import PageOwnable, QueryOwnable
from ..types import Page
from .queries import validated

__all__ = ["apply_filters", "list"]


def apply_filters[E: Entitieable, R](
    self: QueryOwnable[E, R], filters: BaseSchema
) -> tuple[FieldPredicate[E], ...]:
    return tuple(
        FieldPredicate(self.entity, name, Eq(value))
        for name in type(filters).model_fields
        if (value := getattr(filters, name)) is not None
    )


async def list[
    E: Entitieable,
    R: Valuable | Entitieable,
](
    self: PageOwnable[E, R],
    query: BaseQuery[E, object] | None = None,
    *,
    filters: BaseSchema | None = None,
    datar: DataR = Depends(),
) -> Page[R]:
    offset = query.offset_value if query is not None else 0
    limit = query.limit_value if query is not None else Undefined
    page = (
        self.page_schema(items=[], total=0, offset=offset)
        if isinstance(limit, UndefinedType)
        else self.page_schema(items=[], total=0, offset=offset, limit=limit)
    )
    schema = self.filter_schema
    if schema is not None and filters is None:
        filters = schema.model_validate({})
    if filters is not None:
        if schema is None or not isinstance(filters, schema):
            raise FastSproutTypeError(
                "Expected the configured DataS filter schema"
            )
        query = (
            datar.ability(self.entity).query_for(self.entity)
            if query is None
            else query.copy()
        ).where(*self.apply_filters(filters))
    selection = validated(self, datar, query)
    total = await datar.stream(selection.unpaged()).count()
    rows = datar.stream(selection.offset(page.offset).limit(page.limit))
    items = [project_read(item, self.read_schema) async for item in rows]
    return self.page_schema(
        items=items, total=total, offset=page.offset, limit=page.limit
    )
