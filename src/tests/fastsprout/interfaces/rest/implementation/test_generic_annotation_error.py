"""Distinguish unavailable types from names used in annotation metadata."""

import pytest

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class InputSchema(BaseSchema):
    value: int


class BrokenGeneric:
    def __class_getitem__(cls, item: object) -> object:
        raise NameError("generic failed", name="Missing")


async def test_error_from_a_generic_constructor_is_not_a_missing_type() -> None:
    async def native_calculate(
        self: object, request: InputSchema
    ) -> InputSchema:
        return request

    native_calculate.__annotations__["return"] = 'BrokenGeneric["Missing"]'

    @rest
    class CatalogService:
        calculate = action(native_calculate)

    class Catalog(Facade):
        catalog: CatalogService

    api = Rest()
    api.include(Module(Catalog))
    with pytest.raises(FastSproutError, match="generic failed") as error:
        async with TestRest(api.asgi(Boot(api))):
            pass
    assert isinstance(error.value.__cause__, NameError)
