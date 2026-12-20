"""Keep service dependencies alive for streaming actions."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Iterator

import pytest

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import BackgroundTasks, Request, Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


async def test_dependency_field_lives_through_stream() -> None:
    # given
    events: list[str] = []

    async def audit_dependency() -> AsyncIterator[str]:
        events.append("before")
        try:
            yield "audit-value"
        finally:
            events.append("after")

    class PriceSchema(BaseSchema):
        price: int

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        async def calculate(self) -> AsyncIterator[PriceSchema]:
            events.append(self.audit)
            yield PriceSchema(price=12)

    class Catalog(Facade):
        prices: PricesService

    module = Module(Catalog)
    api = Rest()
    api.include(module)

    # when
    async with module as catalog:
        values = [value async for value in catalog.prices.calculate()]
    native_events = events.copy()
    assert native_events == ["before", "audit-value", "after"]
    events.clear()
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/prices")

    # then
    assert values[0].price == 12
    assert response.content == b'{"price":12}\n'
    assert native_events == events == ["before", "audit-value", "after"]


async def test_sync_rest_action_can_use_async_dependency_field() -> None:
    # given
    events: list[str] = []

    async def audit_dependency() -> AsyncIterator[str]:
        events.append("before")
        try:
            yield "audit-value"
        finally:
            events.append("after")

    class PriceSchema(BaseSchema):
        price: int

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        def calculate(self) -> PriceSchema:
            events.append(self.audit)
            return PriceSchema(price=12)

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/prices")

    # then
    assert response.json() == {"price": 12}
    assert events == ["before", "audit-value", "after"]


async def test_closing_stream_closes_dependency_field() -> None:
    # given
    events: list[str] = []

    async def audit_dependency() -> AsyncIterator[str]:
        events.append("before")
        try:
            yield "audit-value"
        finally:
            events.append("after")

    class PriceSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        async def calculate(self) -> AsyncGenerator[PriceSchema, None]:
            yield PriceSchema(value=self.audit)
            yield PriceSchema(value=self.audit)

    class Catalog(Facade):
        prices: PricesService

    # when
    async with Module(Catalog) as catalog:
        stream = catalog.prices.calculate()
        first = await anext(stream)
        await stream.aclose()

    # then
    assert first.value == "audit-value"
    assert events == ["before", "after"]


async def test_sync_generator_runs_dependency_field() -> None:
    # given
    events: list[str] = []

    def audit_dependency() -> str:
        events.append("audit")
        return "value"

    class PriceSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        def calculate(self) -> Iterator[PriceSchema]:
            events.append("item")
            yield PriceSchema(value=self.audit)

    class Catalog(Facade):
        prices: PricesService

    module = Module(Catalog)
    api = Rest()
    api.include(module)

    # when
    async with module as catalog:
        values = list(catalog.prices.calculate())
    native_events = events.copy()
    events.clear()
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/prices")

    # then
    assert values[0].value == "value"
    assert response.content == b'{"value":"value"}\n'
    assert native_events == events == ["audit", "item"]


async def test_sync_generator_in_rest_can_use_async_dependency() -> None:
    # given
    events: list[str] = []

    async def audit_dependency() -> AsyncIterator[str]:
        events.append("before")
        try:
            yield "value"
        finally:
            events.append("after")

    class PriceSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        def calculate(self) -> Iterator[PriceSchema]:
            events.append(self.audit)
            yield PriceSchema(value=self.audit)

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/prices")

    # then
    assert response.content == b'{"value":"value"}\n'
    assert events == ["before", "value", "after"]


async def test_cancelled_action_closes_dependency_field() -> None:
    # given
    events: list[str] = []
    started = asyncio.Event()

    async def audit_dependency() -> AsyncIterator[str]:
        events.append("before")
        try:
            yield "value"
        finally:
            events.append("after")

    class PriceSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        audit = Depends(audit_dependency)

        @rest.query
        async def calculate(self) -> PriceSchema:
            events.append(self.audit)
            started.set()
            await asyncio.Event().wait()
            return PriceSchema(value=self.audit)

    class Catalog(Facade):
        prices: PricesService

    # when
    async with Module(Catalog) as catalog:
        task = asyncio.create_task(catalog.prices.calculate())
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    # then
    assert events == ["before", "value", "after"]


async def test_stream_background_reads_service_field() -> None:
    events: list[str] = []
    gate = asyncio.Barrier(2)

    async def resource(request: Request) -> AsyncIterator[str]:
        value = request.headers["x-value"]
        try:
            yield value
        finally:
            events.append(f"close:{value}")

    class PriceSchema(BaseSchema):
        value: str

    @rest
    class PricesService:
        audit = Depends(resource)

        @rest.query
        async def values(
            self, tasks: BackgroundTasks
        ) -> AsyncIterator[PriceSchema]:
            async def background() -> None:
                await asyncio.wait_for(gate.wait(), timeout=2)
                events.append(self.audit)

            tasks.add_task(background)
            yield PriceSchema(value=self.audit)

    class Catalog(Facade):
        prices: PricesService

    api = Rest()
    api.include(Module(Catalog))

    async with TestRest(api.asgi(Boot(api))) as client:
        responses = await asyncio.gather(
            client.get("/api/catalog/v0/prices", headers={"x-value": "a"}),
            client.get("/api/catalog/v0/prices", headers={"x-value": "b"}),
        )

    assert {response.content for response in responses} == {
        b'{"value":"a"}\n',
        b'{"value":"b"}\n',
    }
    assert sorted(events) == ["a", "b", "close:a", "close:b"]
