"""Prepare REST contract requests and find the mounted service."""

from collections.abc import Iterator
from http import HTTPStatus
from inspect import Parameter, signature
from json import dumps, loads
from typing import Literal

from fastapi import FastAPI
from fastapi.routing import APIRoute
from httpx import AsyncClient
from starlette.routing import Mount

from fastsprout.actions import DataS
from fastsprout.core import (
    BaseSchema,
    FastSproutError,
    Schema,
    TypeAdapter,
    ValidationError,
)
from fastsprout.core.dto.base import DTO
from fastsprout.core.dto.conversion import writable_names
from fastsprout.core.types.identificable import IdentificatableType
from fastsprout.data.entity import Entitieable
from fastsprout.interfaces.common.implementation.contract import group_name
from fastsprout.testing.actions.filters import filter_cases
from fastsprout.testing.actions.samples import field_name, generate_many
from fastsprout.testing.actions.validation import (
    input_name,
    length_cases,
    model_validator,
    number_cases,
)
from fastsprout.testing.actions.validation_inputs import accepts_none
from fastsprout.testing.core import pytest

from .schemas import (
    IdentifierSchema,
    IdentifiersPageSchema,
    ValidationProblemSchema,
)

__all__ = [
    "body_for",
    "check_boundaries",
    "check_bulk_changes",
    "check_filters",
    "check_invalid_bodies",
    "find_resource",
]


def body_for[I: IdentificatableType, R](
    entity: Entitieable[I, R], schema: type[Schema | Entitieable[I, R]]
) -> dict[str, object]:
    """Project a generated entity onto a configured request schema."""
    data = TypeAdapter(dict[str, object]).validate_python(
        TypeAdapter(type(entity)).dump_python(entity, mode="json")
    )
    names = (
        writable_names(type(entity))
        if schema is type(entity)
        else writable_names(schema)
        if issubclass(schema, DTO)
        else {
            field_name(schema, name)
            for name, parameter in signature(schema).parameters.items()
            if parameter.kind
            in (Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY)
        }
    )
    return {
        input_name(schema, name): data[name] for name in names if name in data
    }


def find_resource(app: FastAPI, service: type[object]) -> str:
    group = group_name(service.__name__).replace("_", "-")
    paths = {
        f"{mount.path}{route.path.split(f'/{group}', 1)[0]}/{group}"
        for mount in app.routes
        if isinstance(mount, Mount) and isinstance(mount.app, FastAPI)
        for route in mount.app.routes
        if isinstance(route, APIRoute) and group in route.path.split("/")
    }
    if len(paths) != 1:
        raise FastSproutError(
            f"Cannot identify REST path for {service.__qualname__}"
        )
    return paths.pop()


def invalid_bodies[I: IdentificatableType, R](
    entity: Entitieable[I, R], schema: type[Schema | Entitieable[I, R]]
) -> Iterator[tuple[str, dict[str, object]]]:
    body = body_for(entity, schema)
    model = type(entity) if issubclass(schema, DTO) else schema
    for parameter in signature(model).parameters.values():
        yield from invalid_parameter(
            body, parameter, input_name(schema, parameter.name)
        )
    yield from invalid_bounds(body, model)


def invalid_parameter(
    body: dict[str, object], parameter: Parameter, name: str
) -> Iterator[tuple[str, dict[str, object]]]:
    if name not in body:
        return
    if parameter.default is Parameter.empty:
        missing = body.copy()
        del missing[name]
        yield name, missing
    if parameter.annotation is object:
        return
    if not accepts_none(parameter.annotation):
        yield name, body | {name: None}
    value: object = [] if isinstance(body[name], dict) else {}
    yield name, body | {name: value}


def invalid_bounds[I: IdentificatableType, R](
    body: dict[str, object], schema: type[Schema | Entitieable[I, R]]
) -> Iterator[tuple[str, dict[str, object]]]:
    for name, value, valid in length_cases(schema):
        if not valid and name in body:
            yield name, body | {name: value}
    for name, value, _, valid in number_cases(schema):
        if not valid and name in body:
            serialized: object = loads(dumps(value, default=str))
            yield name, body | {name: serialized}


def valid_boundaries[I: IdentificatableType, R](
    entity: Entitieable[I, R], schema: type[Schema | Entitieable[I, R]]
) -> Iterator[dict[str, object]]:
    body = body_for(entity, schema)
    model = type(entity) if issubclass(schema, DTO) else schema
    validate = model_validator(model)
    lengths = (
        (name, value, valid) for name, value, valid in length_cases(model)
    )
    numbers = (
        (name, value, valid) for name, value, _, valid in number_cases(model)
    )
    for name, value, valid in (*lengths, *numbers):
        if valid and name in body:
            serialized: object = loads(dumps(value, default=str))
            candidate = body | {name: serialized}
            try:
                validate(candidate)
            except ValidationError:
                continue
            yield candidate


async def check_invalid_bodies[I: IdentificatableType, R](
    client: AsyncClient,
    path: str,
    entity: Entitieable[I, R],
    schema: type[Schema | Entitieable[I, R]],
) -> None:
    cases = tuple(invalid_bodies(entity, schema))
    if not cases:
        pytest.skip("No request fields with invalid inputs")
    for name, body in cases:
        response = await client.post(path, json=body)
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        problem = ValidationProblemSchema.model_validate_json(response.content)
        assert any(name in issue.loc for issue in problem.detail)


async def check_boundaries[E: Entitieable](
    client: AsyncClient,
    path: str,
    entity: E,
    schema: type[Schema | E],
    reference_service: DataS[E],
) -> None:
    model = type(entity) if issubclass(schema, DTO) else schema
    if not callable(getattr(model, "model_validate", None)):
        pytest.skip("The request schema does not expose a model validator")
    cases = tuple(valid_boundaries(entity, schema))
    if not cases:
        pytest.skip("No applicable field boundaries")
    for body in cases:
        response = await client.post(path, json=body)
        assert response.status_code == HTTPStatus.CREATED
        identifier = IdentifierSchema.model_validate_json(response.content).id
        await reference_service.delete(
            TypeAdapter(type(entity.id)).validate_python(identifier)
        )


async def check_bulk_changes[E: Entitieable](
    rest_api: tuple[AsyncClient, str],
    data_service: DataS[E],
    reference_service: DataS[E],
    entities: list[E],
    updated: list[E],
    method: Literal["PUT", "PATCH"],
) -> None:
    client, path = rest_api
    schema = (
        data_service.patch_schema
        if method == "PATCH"
        else data_service.update_schema
    )
    await reference_service.bulk_create(entities).to_list()
    response = await client.request(
        method,
        f"{path}/bulk",
        json=[
            {"id": str(item.id), **body_for(item, schema)} for item in updated
        ],
    )
    assert response.status_code == HTTPStatus.OK
    assert len(
        TypeAdapter(list[IdentifierSchema]).validate_json(response.content)
    ) == len(updated)
    for item in updated:
        assert await reference_service.get(item.id) == item


def query_name(schema: type[BaseSchema], name: str) -> str:
    field = schema.model_fields[name]
    if field.alias_priority == 2 and field.alias:
        return field.alias
    return name.replace("_", "-")


async def check_filters[E: Entitieable](
    client: AsyncClient, path: str, service: DataS[E], reference: DataS[E]
) -> None:
    schema = service.filter_schema
    assert schema is not None
    async for filters, expected in filter_cases(
        service, reference, generate_many(service.entity)
    ):
        params = {
            query_name(schema, name): str(value)
            for name, value in filters.model_dump(
                mode="json", exclude_none=True, exclude_unset=True
            ).items()
        }
        response = await client.get(path, params=params)
        assert response.status_code == HTTPStatus.OK
        page = IdentifiersPageSchema.model_validate_json(response.content)
        assert page.total == len(expected)
        assert {str(item.id) for item in page.items} == expected
    fields = {input_name(schema, name): name for name in schema.model_fields}
    empty: dict[str, object] = {name: None for name in fields}
    for name, invalid in invalid_bounds(empty, schema):
        key = query_name(schema, fields[name])
        response = await client.get(path, params={key: str(invalid[name])})
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        problem = ValidationProblemSchema.model_validate_json(response.content)
        assert any(key in issue.loc for issue in problem.detail)
