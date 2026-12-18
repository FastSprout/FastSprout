"""Query errors retain their owning schema when dependencies are rebuilt."""

from collections.abc import Awaitable, Callable
from typing import Annotated

import pytest
from fastapi import (
    Depends,
    Query,
)
from pydantic import ConfigDict, Field, TypeAdapter, model_validator
from pydantic_core import ValidationError

from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import rest
from fastsprout.interfaces.rest.implementation.query_errors import (
    query_validator,
)
from fastsprout.interfaces.rest.implementation.query_models import query_model
from fastsprout.modular import Facade
from fastsprout.testing.interfaces import TestRest

from .query_override_support import (
    DefaultSchema,
    ExplicitSchema,
    GenericQuery,
    NestedQueryDefault,
    ResultSchema,
    app_for,
    default,
    explicit,
)


class TestQueryOverrideErrors:
    async def test_type_aliases_in_rebuilt_dependencies(self) -> None:
        # given
        async def nested(value: NestedQueryDefault) -> DefaultSchema:
            return value

        async def generic(value: GenericQuery[DefaultSchema]) -> DefaultSchema:
            return value

        @rest.query
        async def find_items(
            first: Annotated[DefaultSchema, Depends(nested)],
            second: Annotated[DefaultSchema, Depends(generic)],
        ) -> ResultSchema:
            return ResultSchema(value=first.price_limit + second.price_limit)

        class Catalog(Facade):
            find: Callable[..., Awaitable[ResultSchema]] = find_items

        app = app_for(Catalog)

        # when
        async with TestRest(app) as client:
            valid = await client.get("/api/catalog/v0/find?price-limit=3")
            invalid = await client.get("/api/catalog/v0/find?price-limit=0")

        # then
        assert valid.status_code == 200, valid.text
        assert valid.json()["value"] == 6
        assert invalid.status_code == 422
        assert [item["loc"] for item in invalid.json()["detail"]] == [
            ["query", "price-limit"],
            ["query", "price-limit"],
        ]

    def test_non_mapping_input_keeps_the_schema_validation_error(self) -> None:
        # given
        projection = TypeAdapter(query_model(DefaultSchema))

        # when
        with pytest.raises(ValidationError) as native:
            DefaultSchema.model_validate(42, from_attributes=True)
        with pytest.raises(ValidationError) as projected:
            projection.validate_python(42)

        # then
        assert (
            projected.value.errors()[0]["type"]
            == native.value.errors()[0]["type"]
        )

    def test_unrelated_validation_locations_remain_unchanged(self) -> None:
        # given
        def validate(
            value: object,
            values: dict[str, object],
            *,
            loc: tuple[str | int, ...] = (),
        ) -> tuple[object, list[dict[str, object]]]:
            return value, [{"loc": (*loc, "other"), "type": "missing"}]

        wrapped = query_validator(
            validate, {"price-limit": "priceLimit"}, "marker"
        )

        # when
        _, errors = wrapped({}, {}, loc=("query",))

        # then
        assert errors == [{"loc": ("query", "other"), "type": "missing"}]

    async def test_unaliased_field_can_share_a_query_model(self) -> None:
        # given
        class FiltersSchema(BaseSchema):
            model_config = ConfigDict(alias_generator=None)
            price_limit: int
            plain: int = Field(alias=None)

        async def filters(
            value: Annotated[FiltersSchema, Query()],
        ) -> FiltersSchema:
            return value

        @rest.query
        async def find_items(
            value: Annotated[FiltersSchema, Depends(filters)],
        ) -> ResultSchema:
            return ResultSchema(value=value.price_limit + value.plain)

        class Catalog(Facade):
            find: Callable[..., Awaitable[ResultSchema]] = find_items

        app = app_for(Catalog)

        # when
        async with TestRest(app) as client:
            response = await client.get(
                "/api/catalog/v0/find?price-limit=3&plain=4"
            )

        # then
        assert response.status_code == 200
        assert response.json()["value"] == 7

    async def test_unrelated_explicit_alias_keeps_its_own_error_location(
        self,
    ) -> None:
        # given
        @rest.query
        async def find_items(
            first: Annotated[DefaultSchema, Depends(default)],
            second: Annotated[ExplicitSchema, Depends(explicit)],
        ) -> ResultSchema:
            return ResultSchema(value=first.price_limit + second.value)

        class Catalog(Facade):
            find: Callable[..., Awaitable[ResultSchema]] = find_items

        app = app_for(Catalog)
        # when
        async with TestRest(app) as client:
            response = await client.get(
                "/api/catalog/v0/find?price-limit=0&priceLimit=0"
            )

        # then
        assert response.status_code == 422
        assert [item["loc"] for item in response.json()["detail"]] == [
            ["query", "price-limit"],
            ["query", "priceLimit"],
        ]

    async def test_duplicate_alias_error_keeps_the_extra_input_name(
        self,
    ) -> None:
        # given
        class StrictSchema(BaseSchema):
            model_config = ConfigDict(extra="forbid")
            price_limit: int

        async def filters(
            value: Annotated[StrictSchema, Query()],
        ) -> StrictSchema:
            return value

        @rest.query
        async def find_items(
            value: Annotated[StrictSchema, Depends(filters)],
        ) -> ResultSchema:
            return ResultSchema(value=value.price_limit)

        class Catalog(Facade):
            find: Callable[..., Awaitable[ResultSchema]] = find_items

        app = app_for(Catalog)
        # when
        async with TestRest(app) as client:
            response = await client.get(
                "/api/catalog/v0/find?price-limit=3&priceLimit=7"
            )

        # then
        assert response.status_code == 422
        error = response.json()["detail"][0]
        assert error["loc"] == ["query", "priceLimit"]
        assert error["input"] == "7"

    async def test_model_level_error_does_not_expose_internal_marker(
        self,
    ) -> None:
        # given
        class RejectedSchema(BaseSchema):
            price_limit: int

            @model_validator(mode="before")
            @classmethod
            def reject(cls, _: object) -> object:
                raise ValueError("rejected")

        async def filters(
            value: Annotated[RejectedSchema, Query()],
        ) -> RejectedSchema:
            return value

        @rest.query
        async def find_items(
            value: Annotated[RejectedSchema, Depends(filters)],
        ) -> ResultSchema:
            return ResultSchema(value=value.price_limit)

        class Catalog(Facade):
            find: Callable[..., Awaitable[ResultSchema]] = find_items

        app = app_for(Catalog)
        # when
        async with TestRest(app) as client:
            response = await client.get("/api/catalog/v0/find?price-limit=3")

        # then
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["query"]

    async def test_numeric_validation_location_is_preserved(self) -> None:
        # given
        class IndexedSchema(BaseSchema):
            price_limit: int

            @model_validator(mode="before")
            @classmethod
            def reject(cls, _: object) -> object:
                raise ValidationError.from_exception_data(
                    "IndexedSchema",
                    [{"type": "int_parsing", "loc": (0,), "input": "bad"}],
                )

        async def filters(
            value: Annotated[IndexedSchema, Query()],
        ) -> IndexedSchema:
            return value

        @rest.query
        async def find_items(
            value: Annotated[IndexedSchema, Depends(filters)],
        ) -> ResultSchema:
            return ResultSchema(value=value.price_limit)

        class Catalog(Facade):
            find: Callable[..., Awaitable[ResultSchema]] = find_items

        app = app_for(Catalog)

        # when
        async with TestRest(app) as client:
            response = await client.get("/api/catalog/v0/find?price-limit=3")

        # then
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["query", 0]
