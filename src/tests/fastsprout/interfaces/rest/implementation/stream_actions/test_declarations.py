from collections.abc import AsyncIterator, Callable
from typing import get_type_hints

import pytest
from fastapi.routing import APIRoute

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.common import Binding, declare
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest

type NumberStream[T] = AsyncIterator[T]


class NumberSchema(BaseSchema):
    value: int


@pytest.mark.asyncio
async def test_aliased_stream_is_exposed_and_documented() -> None:
    @rest.query
    async def exposed_values() -> NumberStream[int]:
        yield 3

    class Public(Facade):
        values: Callable[..., NumberStream[int]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    def operation_id(route: APIRoute) -> str:
        assert get_type_hints(route.endpoint)["return"] == AsyncIterator[int]
        return route.name

    app.router.generate_unique_id_function = operation_id
    async with TestRest(app) as client:
        response = await client.get("/api/public/v0/values")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert response.content == b"3\n"
    assert (
        schema["paths"]["/values"]["get"]["responses"]["200"]["content"][
            "application/jsonl"
        ]["itemSchema"]["type"]
        == "integer"
    )


@pytest.mark.asyncio
async def test_standalone_generator_action_resolves_dependencies() -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    @rest.query
    @rest.get()
    async def values(value: int = Depends(resource)) -> AsyncIterator[int]:
        yield value + 1

    assert [item async for item in values()] == [4]
    assert events == ["open", "close"]


@pytest.mark.asyncio
async def test_generator_action_is_callable_directly() -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    @rest.query
    async def exposed_values(
        value: int = Depends(resource),
    ) -> AsyncIterator[int]:
        try:
            yield value
            yield value + 1
        finally:
            events.append("generator closed")

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

    module = Module(Public)
    async with module as public:
        assert [item async for item in public.values()] == [3, 4]
    assert events == ["open", "generator closed", "close"]


@pytest.mark.asyncio
async def test_generator_action_on_a_structural_facade() -> None:
    @rest.query
    async def exposed_values(
        value: int = Depends(lambda: 3),
    ) -> AsyncIterator[int]:
        yield value

    class Public:
        values: Callable[..., AsyncIterator[int]] = exposed_values

        @classmethod
        def __help__(cls) -> str:
            return "Public actions"

    async with Module(Public) as public:
        assert [item async for item in public.values()] == [3]


@pytest.mark.asyncio
async def test_generator_action_is_exposed_through_rest() -> None:
    @rest.query
    async def exposed_values() -> AsyncIterator[int]:
        yield 3
        yield 4

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/public/v0/values")
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert response.content == b"3\n4\n"
    assert (
        schema["paths"]["/values"]["get"]["responses"]["200"]["content"][
            "application/jsonl"
        ]["itemSchema"]["type"]
        == "integer"
    )


@pytest.mark.asyncio
async def test_generator_action_in_a_rest_group() -> None:
    @rest
    class ValuesService:
        @rest.query
        async def list(self) -> AsyncIterator[NumberSchema]:
            yield NumberSchema(value=3)

    class Public(Facade):
        values: ValuesService

        def __init__(self, values: ValuesService = Depends()) -> None:
            self.values = values

    api = Rest()
    api.include(Module(Public))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/public/v0/values")

    assert response.content == b'{"value":3}\n'


@pytest.mark.asyncio
async def test_group_declaration_wraps_a_generator_without_method_decorator() -> (
    None
):
    @rest
    class ValuesService:
        # Exercise stream action discovery through the class declaration.
        # pylint: disable-next=missing-action-decorator
        async def list(
            self, value: int = Depends(lambda: 3)
        ) -> AsyncIterator[NumberSchema]:
            yield NumberSchema(value=value)

    class Public(Facade):
        values: ValuesService

        def __init__(self, values: ValuesService = Depends()) -> None:
            self.values = values

    api = Rest()
    api.include(Module(Public))
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.post("/api/public/v0/values")

    assert response.content == b'{"value":3}\n'


@pytest.mark.asyncio
async def test_generator_with_passive_interface_binding_resolves_dependencies() -> (
    None
):
    def interface[T](target: T) -> T:
        return declare(target, Binding())

    @interface
    async def exposed_values(
        value: int = Depends(lambda: 3),
    ) -> AsyncIterator[int]:
        yield value

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

    async with Module(Public) as public:
        assert [value async for value in public.values()] == [3]
