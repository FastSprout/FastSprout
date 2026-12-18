"""Resolve action annotations once when a later type is not available yet."""

from __future__ import annotations

from contextlib import nullcontext
from inspect import signature
from typing import TYPE_CHECKING, Annotated, no_type_check

import pytest

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest

if TYPE_CHECKING:

    class LaterSchema(BaseSchema):
        value: int

    class OtherSchema(BaseSchema): ...


calls: list[str] = []


def metadata() -> str:
    calls.append("evaluated")
    return "metadata"


def define_later_type() -> str:
    calls.append("evaluated")
    globals()["LaterSchema"] = int
    return "metadata"


def invalid_metadata() -> str:
    calls.append("evaluated")
    raise NameError("metadata failed", name="LaterSchema")


def invalid_metadata_type() -> str:
    calls.append("evaluated")
    raise TypeError("metadata failed")


class InputSchema(BaseSchema):
    value: int


def test_unresolved_later_type_does_not_repeat_metadata() -> None:
    calls.clear()

    @rest
    class CatalogService:
        @action
        async def calculate(
            self, request: Annotated[InputSchema, metadata()]
        ) -> LaterSchema:
            raise NotImplementedError

    assert calls == ["evaluated"]


def test_unresolved_nested_type_does_not_repeat_metadata() -> None:
    calls.clear()

    @rest
    class CatalogService:
        @action
        async def calculate(
            self, request: Annotated[InputSchema, metadata()]
        ) -> list[LaterSchema]:
            raise NotImplementedError

    assert calls == ["evaluated"]


def test_nested_type_can_be_introduced_by_earlier_metadata() -> None:
    calls.clear()
    try:
        with pytest.raises(FastSproutError, match="requires a Schema result"):

            @rest
            class CatalogService:
                @action
                async def calculate(
                    self, request: Annotated[InputSchema, define_later_type()]
                ) -> list[LaterSchema]:
                    raise NotImplementedError
    finally:
        globals().pop("LaterSchema", None)

    assert calls == ["evaluated"]


def test_nested_type_does_not_hide_metadata_name_error() -> None:
    calls.clear()

    with pytest.raises(NameError, match="metadata failed"):

        @rest
        class CatalogService:
            @action
            async def calculate(
                self, request: Annotated[InputSchema, invalid_metadata()]
            ) -> list[LaterSchema]:
                raise NotImplementedError

    assert calls == ["evaluated"]


def test_no_type_check_does_not_evaluate_metadata() -> None:
    calls.clear()

    @rest
    class CatalogService:
        @action
        @no_type_check
        async def calculate(
            self, request: Annotated[InputSchema, metadata()]
        ) -> list[LaterSchema]:
            raise NotImplementedError

    assert calls == []


def test_no_type_check_allows_unparseable_string_annotations() -> None:
    @no_type_check
    async def native_calculate(self: object) -> object:
        raise NotImplementedError

    native_calculate.__annotations__["return"] = "not valid!"

    @rest
    class CatalogService:
        calculate = action(native_calculate)


@pytest.mark.parametrize("invalid_metadata", [False, True])
def test_custom_signature_with_unavailable_type(
    invalid_metadata: bool,
) -> None:
    calls.clear()

    async def native_calculate(
        self: object, request: InputSchema
    ) -> InputSchema:
        return request

    original = signature(native_calculate)
    request = original.parameters["request"]
    if invalid_metadata:
        request = request.replace(annotation="LaterSchema")
    vars(native_calculate)["__signature__"] = original.replace(
        parameters=[original.parameters["self"], request],
        return_annotation=(
            "Annotated[InputSchema, invalid_metadata_type()]"
            if invalid_metadata
            else "LaterSchema"
        ),
    )

    expectation = (
        pytest.raises(FastSproutError, match="metadata failed")
        if invalid_metadata
        else nullcontext()
    )
    with expectation:

        @rest
        class CatalogService:
            calculate = action(native_calculate)

    assert calls == (["evaluated"] if invalid_metadata else [])


def test_nested_type_before_another_unresolved_type_remains_declarable() -> (
    None
):
    @rest
    class CatalogService:
        @action
        async def calculate(self, request: list[LaterSchema]) -> OtherSchema:
            raise NotImplementedError


def test_nested_type_does_not_repeat_earlier_metadata() -> None:
    calls.clear()

    @rest
    class CatalogService:
        @action
        async def calculate(
            self,
            request: Annotated[InputSchema, metadata()],
            dependency: OtherSchema = Depends(),
        ) -> list[LaterSchema]:
            raise NotImplementedError

    assert calls == ["evaluated"]


async def test_later_schema_is_resolved_for_a_rest_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls.clear()

    @rest
    class CatalogService:
        @action
        async def calculate(
            self, request: Annotated[InputSchema, metadata()]
        ) -> LaterSchema:
            return LaterSchema(value=request.value)

    assert calls == ["evaluated"]
    monkeypatch.setitem(globals(), "LaterSchema", InputSchema)

    class Public(Facade):
        catalog: CatalogService = CatalogService()

    api = Rest()
    api.include(Module(Public))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.request(
            "POST", "/api/public/v0/catalog", json={"value": 3}
        )

    assert response.status_code == 200
    assert response.json() == {"value": 3}


def test_earlier_metadata_can_define_the_later_type() -> None:
    calls.clear()
    try:
        with pytest.raises(FastSproutError, match="requires a Schema result"):

            @rest
            class CatalogService:
                @action
                async def calculate(
                    self, request: Annotated[InputSchema, define_later_type()]
                ) -> LaterSchema:
                    raise NotImplementedError
    finally:
        globals().pop("LaterSchema", None)

    assert calls == ["evaluated"]


def test_metadata_name_error_is_not_treated_as_an_unresolved_type() -> None:
    calls.clear()

    with pytest.raises(NameError, match="metadata failed"):

        @rest
        class CatalogService:
            @action
            async def calculate(
                self, request: Annotated[InputSchema, invalid_metadata()]
            ) -> LaterSchema:
                raise NotImplementedError

    assert calls == ["evaluated"]


def test_metadata_type_error_keeps_group_validation_error() -> None:
    calls.clear()

    with pytest.raises(FastSproutError, match="metadata failed"):

        @rest
        class CatalogService:
            @action
            async def calculate(
                self, request: Annotated[InputSchema, invalid_metadata_type()]
            ) -> LaterSchema:
                raise NotImplementedError

    assert calls == ["evaluated"]


def test_metadata_error_after_unresolved_nested_type_is_reported() -> None:
    calls.clear()

    with pytest.raises(FastSproutError, match="metadata failed"):

        @rest
        class CatalogService:
            @action
            async def calculate(
                self, request: list[LaterSchema]
            ) -> Annotated[InputSchema, invalid_metadata_type()]:
                raise NotImplementedError

    assert calls == ["evaluated"]
