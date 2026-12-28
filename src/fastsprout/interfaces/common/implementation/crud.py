"""Build validated CRUD request and response models."""

from collections.abc import Callable
from copy import copy
from functools import partial
from typing import cast

from pydantic import BaseModel, ConfigDict, ValidationError, create_model
from pydantic_core import ErrorDetails, PydanticUndefined

from fastsprout.core import FastSproutError, Schema
from fastsprout.core.dto.base import DTO
from fastsprout.data.entity import Entitieable

__all__ = ["CrudBodyError", "convert_body", "projected_model"]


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
