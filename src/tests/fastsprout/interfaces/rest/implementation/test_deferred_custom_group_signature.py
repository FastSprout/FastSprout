"""An explicit method signature resolves its annotations in order."""

from collections.abc import Awaitable, Callable
from inspect import signature
from typing import Annotated

import pytest

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class InputSchema(BaseSchema):
    value: int


calls: list[str] = []


def metadata() -> str:
    calls.append("evaluated")
    return "metadata"


def configured_action(
    request_annotation: str,
    result_annotation: object,
) -> Callable[[object, InputSchema], Awaitable[InputSchema]]:
    async def native_calculate(
        self: object, request: Annotated[InputSchema, "native"]
    ) -> InputSchema:
        return request

    original = signature(native_calculate)
    request = original.parameters["request"].replace(
        annotation=request_annotation
    )
    vars(native_calculate)["__signature__"] = original.replace(
        parameters=[original.parameters["self"], request],
        return_annotation=result_annotation,
    )
    return native_calculate


@pytest.mark.parametrize("conditional", [False, True])
async def test_custom_signature_resolves_before_a_rest_request(
    monkeypatch: pytest.MonkeyPatch,
    conditional: bool,
) -> None:
    calls.clear()

    @rest
    class CatalogService:
        calculate = action(
            configured_action(
                "Annotated[InputSchema, metadata()]",
                "LaterSchema if True else InputSchema"
                if conditional
                else "LaterSchema",
            )
        )

    assert calls == []
    monkeypatch.setitem(globals(), "LaterSchema", InputSchema)

    class Public(Facade):
        catalog: CatalogService

    api = Rest()
    api.include(Module(Public))
    async with TestRest(api.asgi(Boot(api))) as client:
        assert calls == ["evaluated"]
        response = await client.post(
            "/api/public/v0/catalog", json={"value": 3}
        )
        assert calls == ["evaluated", "evaluated"]
        repeated = await client.post(
            "/api/public/v0/catalog", json={"value": 4}
        )

    assert response.status_code == 200
    assert response.json() == {"value": 3}
    assert repeated.json() == {"value": 4}
    assert calls == ["evaluated", "evaluated", "evaluated"]
