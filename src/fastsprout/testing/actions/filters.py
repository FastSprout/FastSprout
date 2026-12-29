"""Compare list results with the service predicates evaluated in memory."""

from collections.abc import AsyncIterator, Iterator

from fastsprout.actions import DataS
from fastsprout.core import BaseSchema, ValidationError
from fastsprout.data.entity import Entitieable

from .samples import generate_many
from .validation import length_cases, number_cases

__all__ = ["check_listing", "filter_cases"]


async def check_listing[E: Entitieable](
    service: DataS[E], reference: DataS[E], entity: E
) -> None:
    if service.filter_schema is None:
        await reference.create(entity)
        assert entity in (await service.list()).items
        return
    async for filters, expected in filter_cases(
        service, reference, generate_many(type(entity))
    ):
        page = await service.list(filters=filters)
        assert page.total == len(expected)
        assert {str(item.id) for item in page.items} == expected


def inputs(schema: type[BaseSchema], entity: object) -> Iterator[BaseSchema]:
    base = {
        name: getattr(entity, name)
        for name, field in schema.model_fields.items()
        if field.is_required()
    }
    yield schema.model_validate(base)
    values = (
        (name, getattr(entity, name))
        for name in schema.model_fields
        if hasattr(entity, name)
    )
    numbers = (
        (name, value) for name, value, _, valid in number_cases(schema) if valid
    )
    lengths = (
        (name, value) for name, value, valid in length_cases(schema) if valid
    )
    for name, value in (*values, *numbers, *lengths):
        try:
            yield schema.model_validate(base | {name: value})
        except ValidationError:
            continue


async def filter_cases[E: Entitieable](
    service: DataS[E], reference: DataS[E], entities: list[E]
) -> AsyncIterator[tuple[BaseSchema, set[str]]]:
    schema = service.filter_schema
    assert schema is not None
    for entity in entities:
        await reference.create(entity)
    for entity in entities:
        for filters in inputs(schema, entity):
            matching = entities
            for predicate in service.apply_filters(filters):
                matching = [item for item in matching if await predicate(item)]
            yield filters, {str(item.id) for item in matching}
