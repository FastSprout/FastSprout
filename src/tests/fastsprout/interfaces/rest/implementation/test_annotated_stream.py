from collections.abc import AsyncIterator, Callable
from typing import Annotated

import pytest
from fastapi.exceptions import ResponseValidationError
from pydantic import PositiveInt

from fastsprout.boot import Boot
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest

type NumberStream[T] = AsyncIterator[T]


@pytest.mark.asyncio
@pytest.mark.parametrize("number", [3, 0])
async def test_annotated_stream_matches_native_item_validation(
    number: int,
) -> None:
    async def native(value: int) -> AsyncIterator[PositiveInt]:
        yield value

    @rest.get("/values/{value}")
    async def exposed_values(
        value: int,
    ) -> Annotated[NumberStream[PositiveInt], "numbers"]:
        yield value

    class Public(Facade):
        values: Callable[
            ..., Annotated[NumberStream[PositiveInt], "numbers"]
        ] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.get("/native/{value}")(native)

    async with TestRest(app) as client:
        if number > 0:
            response = await client.get(f"/api/public/v0/values/{number}")
            reference = await client.get(f"/native/{number}")
            assert response.content == reference.content == b"3\n"
        else:
            with pytest.raises(ResponseValidationError) as response_error:
                await client.get(f"/api/public/v0/values/{number}")
            with pytest.raises(ResponseValidationError) as native_error:
                await client.get(f"/native/{number}")
            assert response_error.value.errors() == native_error.value.errors()
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    operation = schema["paths"]["/values/{value}"]["get"]
    item = operation["responses"]["200"]["content"]["application/jsonl"][
        "itemSchema"
    ]
    assert item["type"] == "integer"
    assert item["exclusiveMinimum"] == 0
