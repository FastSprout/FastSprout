"""Build validated CRUD request and response models."""

from collections.abc import Callable
from copy import copy
from functools import partial
from typing import cast

from pydantic import BaseModel, ConfigDict, ValidationError, create_model
from pydantic_core import ErrorDetails, PydanticUndefined

from fastsprout.actions.service.datas import Page
from fastsprout.actions.service.datas.protocols.joinable import Joinable
from fastsprout.core import Schema
from fastsprout.core.dto.base import DTO
from fastsprout.core.dto.conversion import field_names
from fastsprout.core.exceptions import FastSproutError, FastSproutTypeError
from fastsprout.core.types.identificable import IdentificatorType
from fastsprout.core.types.protocols.identificable import Identificatable
from fastsprout.data import DataR
from fastsprout.data.entity import Entitieable

__all__ = [
    "CrudBodyError",
    "CrudRead",
    "convert_body",
    "projected_model",
    "read_model",
    "related_entity",
]


class CrudBodyError(FastSproutError):
    def __init__(self, error: ValidationError) -> None:
        super().__init__(str(error))
        self.details: list[ErrorDetails] = error.errors()


def projected_model(
    entity: type[BaseModel],
    names: frozenset[str],
    suffix: str,
    *,
    optional_fields: bool = False,
) -> type[BaseModel]:
    fields: dict[str, tuple[object, object]] = {}
    for name, field in entity.model_fields.items():
        if name in names:
            definition = copy(field)
            if optional_fields:
                definition.default = PydanticUndefined
                definition.default_factory = lambda: PydanticUndefined
            fields[name] = (field.annotation, definition)
    build_model = partial(
        create_model,
        f"{entity.__name__}{suffix}",
        __module__=entity.__module__,
        __config__=ConfigDict(extra="forbid", from_attributes=True),
    )
    return cast(Callable[..., type[BaseModel]], build_model)(**fields)


def convert_body[T: Schema | Entitieable](
    payload: BaseModel, configured: type[T], *, partial: bool = False
) -> T:
    if isinstance(payload, configured):
        return payload
    if issubclass(configured, BaseModel) and not issubclass(configured, DTO):
        if partial:
            return configured.model_construct(
                **payload.model_dump(exclude_unset=True, by_alias=True)
            )
        try:
            return configured.model_validate(
                payload.model_dump(exclude_unset=True, by_alias=True)
            )
        except ValidationError as error:
            raise CrudBodyError(error) from error
    return configured(
        **{name: getattr(payload, name) for name in payload.model_fields_set}
    )


def read_model[E: Entitieable](
    entity: type[BaseModel],
    readable: frozenset[str],
    joins: tuple[Joinable[E], ...],
) -> type[BaseModel]:
    fields: dict[str, tuple[object, object]] = {}
    for join in joins:
        name = join.name
        target = join.target
        if (
            (name in readable and name in entity.model_fields)
            or not isinstance(target, type)
            or not issubclass(target, BaseModel)
        ):
            raise FastSproutError(f"Invalid REST CRUD join {name!r}")
        model = projected_model(
            target, field_names(join.target, "read"), "Read"
        )
        fields[name] = (model | None, ...)
    keys = {join.field.name for join in joins}
    base = projected_model(entity, readable - keys, "Read")
    build_model = partial(
        create_model, f"{base.__name__}WithJoins", __base__=base
    )
    return cast(Callable[..., type[BaseModel]], build_model)(**fields)


def related_entity[E: Entitieable](
    join: Joinable[E],
    matches: dict[IdentificatorType, Entitieable[IdentificatorType, object]],
    row: E,
) -> Entitieable[IdentificatorType, object] | None:
    key = join.field(row)
    if key is None:
        return None
    if not isinstance(key, Identificatable):
        raise FastSproutTypeError(f"Invalid key for DataS join {join.name!r}")
    return matches.get(key)


class CrudRead[E: Entitieable]:
    def __init__(
        self, model: type[BaseModel], joins: tuple[Joinable[E], ...]
    ) -> None:
        self.model = model
        self.joins = joins

    async def serialize(
        self,
        result: object,
        response: type[BaseModel],
        datar: object,
    ) -> BaseModel:
        if not self.joins:
            return response.model_validate(result, from_attributes=True)
        if not isinstance(datar, DataR):
            raise FastSproutError("REST CRUD join requires DataR")
        if isinstance(result, Page):
            rows = await self.rows(cast(list[E], list(result.items)), datar)
            return response.model_validate({**vars(result), "items": rows})
        return response.model_validate(
            (await self.rows([cast(E, result)], datar))[0]
        )

    async def rows(
        self, rows: list[E], datar: DataR
    ) -> list[dict[str, object]]:
        related = [(join, await join.load(rows, datar)) for join in self.joins]
        fields = self.model.model_fields.keys() - {
            join.name for join in self.joins
        }
        return [
            {
                **{name: getattr(row, name) for name in fields},
                **{
                    join.name: related_entity(join, matches, row)
                    for join, matches in related
                },
            }
            for row in rows
        ]
