"""An explicit method signature resolves its annotations in order."""

from collections.abc import Awaitable, Callable
from contextlib import nullcontext
from inspect import signature
from typing import Annotated, no_type_check

import pytest

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class InputSchema(BaseSchema):
    value: int


calls: list[str] = []


def metadata() -> str:
    calls.append("evaluated")
    return "metadata"


def invalid_metadata() -> str:
    calls.append("evaluated")
    raise NameError("metadata failed", name="LaterSchema")


def invalid_metadata_type() -> str:
    calls.append("evaluated")
    raise TypeError("metadata failed")


def define_later_type() -> str:
    calls.append("evaluated")
    globals()["LaterSchema"] = int
    return "metadata"


def configured_action(
    request_annotation: str,
    result_annotation: str,
    *,
    skip_native_type_check: bool = False,
) -> Callable[[object, InputSchema], Awaitable[InputSchema]]:
    async def native_calculate(
        self: object, request: Annotated[InputSchema, "native"]
    ) -> InputSchema:
        return request

    if skip_native_type_check:
        no_type_check(native_calculate)
    original = signature(native_calculate)
    request = original.parameters["request"].replace(
        annotation=request_annotation
    )
    vars(native_calculate)["__signature__"] = original.replace(
        parameters=[original.parameters["self"], request],
        return_annotation=result_annotation,
    )
    return native_calculate


@pytest.mark.parametrize("skip_native_type_check", [False, True])
def test_unavailable_signature_type_does_not_repeat_metadata(
    skip_native_type_check: bool,
) -> None:
    calls.clear()

    @rest
    class CatalogService:
        calculate = action(
            configured_action(
                "Annotated[InputSchema, metadata()]",
                "list[LaterSchema]",
                skip_native_type_check=skip_native_type_check,
            )
        )

    assert calls == ["evaluated"]


def test_custom_signature_does_not_hide_metadata_errors() -> None:
    calls.clear()
    with pytest.raises(NameError, match="metadata failed"):

        @rest
        class CatalogService:
            calculate = action(
                configured_action(
                    "Annotated[InputSchema, invalid_metadata()]",
                    "list[LaterSchema]",
                )
            )

    assert calls == ["evaluated"]


def test_custom_signature_validates_type_defined_by_metadata() -> None:
    calls.clear()
    try:
        with pytest.raises(FastSproutError, match="requires a Schema result"):

            @rest
            class CatalogService:
                calculate = action(
                    configured_action(
                        "Annotated[InputSchema, define_later_type()]",
                        "list[LaterSchema]",
                    )
                )
    finally:
        globals().pop("LaterSchema", None)

    assert calls == ["evaluated"]


@pytest.mark.parametrize("invalid_metadata", [False, True])
def test_custom_signature_handles_unresolved_conditional_type(
    invalid_metadata: bool,
) -> None:
    calls.clear()
    conditional = "LaterSchema if True else InputSchema"
    expectation = (
        pytest.raises(FastSproutError, match="metadata failed")
        if invalid_metadata
        else nullcontext()
    )
    with expectation:

        @rest
        class CatalogService:
            calculate = action(
                configured_action(
                    conditional if invalid_metadata else "InputSchema",
                    "Annotated[InputSchema, invalid_metadata_type()]"
                    if invalid_metadata
                    else conditional,
                )
            )

    assert calls == (["evaluated"] if invalid_metadata else [])


async def test_custom_signature_resolves_before_a_rest_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls.clear()

    @rest
    class CatalogService:
        calculate = action(
            configured_action(
                "Annotated[InputSchema, metadata()]", "LaterSchema"
            )
        )

    assert calls == ["evaluated"]
    monkeypatch.setitem(globals(), "LaterSchema", InputSchema)

    class Public(Facade):
        catalog: CatalogService

    api = Rest()
    api.include(Module(Public))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.post(
            "/api/public/v0/catalog", json={"value": 3}
        )

    assert response.status_code == 200
    assert response.json() == {"value": 3}
