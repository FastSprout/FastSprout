"""Preserve returned generator identity and its enclosing arguments."""

from asyncio import gather
from collections.abc import AsyncGenerator
from gc import collect
from weakref import ref

import pytest
from fastapi import Depends as NativeDepends
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from fastsprout.actions import action
from fastsprout.core import Depends
from fastsprout.core.depends.errors import DependencyTypeError
from fastsprout.interfaces.rest import rest
from fastsprout.modular import Facade, Module


async def test_returned_group_stream_keeps_outer_arguments_and_identity() -> (
    None
):
    # given
    def provide(key: str) -> str:
        return key

    @rest
    class ValuesService:
        value = Depends(provide)

        @rest.query
        async def values(self) -> AsyncGenerator[str, None]:
            yield self.value

    service = ValuesService()
    created: dict[str, AsyncGenerator[str, None]] = {}

    @action
    async def start(key: str) -> AsyncGenerator[str, None]:
        stream = service.values()
        created[key] = stream
        return stream

    # when
    first, second = await gather(start("first"), start("second"))

    # then
    assert first is created["first"]
    assert second is created["second"]
    assert [item async for item in second] == ["second"]
    assert [item async for item in first] == ["first"]


async def test_unconsumed_returned_stream_releases_outer_arguments() -> None:
    class Key:
        pass

    def provide(key: Key) -> Key:
        return key

    @rest
    class ValuesService:
        value = Depends(provide)

        @rest.query
        async def values(self) -> AsyncGenerator[Key, None]:
            yield self.value

    service = ValuesService()

    @action
    async def start(key: Key) -> AsyncGenerator[Key, None]:
        return service.values()

    key = Key()
    reference = ref(key)
    stream = await start(key)
    del key
    assert reference() is not None
    del stream
    collect()
    assert reference() is None


async def test_returned_stream_keeps_module_boundaries() -> None:
    def provide(key: str) -> str:
        return key

    @rest
    class ValuesService:
        value = Depends(provide)

        @rest.query
        async def values(self) -> AsyncGenerator[str, None]:
            yield self.value

    @action
    class ConsumerService:
        @action
        async def start(
            self, values: ValuesService, key: str
        ) -> AsyncGenerator[str, None]:
            return values.values()

    class Public(Facade):
        values: ValuesService
        consumer: ConsumerService

    class Other(Facade):
        consumer: ConsumerService

    async with Module(Public) as public, Module(Other) as other:
        first, second = await gather(
            public.consumer.start(public.values, "first"),
            public.consumer.start(public.values, "second"),
        )
        assert [item async for item in second] == ["second"]
        assert [item async for item in first] == ["first"]

        foreign = await other.consumer.start(public.values, "foreign")
        with pytest.raises(DependencyTypeError, match="key"):
            _ = [item async for item in foreign]


async def test_generator_action_as_native_fastapi_dependency() -> None:
    events: list[str] = []

    @rest.query
    async def resource() -> AsyncGenerator[int, None]:
        events.append("open")
        try:
            yield 7
        finally:
            events.append("close")

    app = FastAPI()

    @app.get("/")
    async def read(value: int = NativeDepends(resource)) -> dict[str, int]:
        return {"value": value}

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/")

    assert response.json() == {"value": 7}
    assert events == ["open", "close"]
