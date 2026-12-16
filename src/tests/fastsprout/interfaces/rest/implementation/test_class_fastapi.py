from asyncio import gather
from collections.abc import AsyncIterator, Iterator
from functools import partial
from typing import Annotated

import pytest
from anyio import Event, fail_after
from fastapi import BackgroundTasks, Query
from fastapi import Depends as FastDepends
from httpx import ASGITransport, AsyncClient
from pydantic import RootModel
from pydantic_settings import BaseSettings
from starlette.requests import ClientDisconnect
from starlette.types import Message, Receive, Scope, Send

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import Depends, Schema
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class TextSchema(RootModel[str], Schema):
    pass


class NumberSchema(RootModel[int], Schema):
    pass


@pytest.mark.asyncio
async def test_class_streams_isolate_inherited_group_across_modules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Settings(BaseSettings):
        value: int

    entered = {1: Event(), 2: Event()}

    @rest
    class GroupService:
        @classmethod
        @rest.query
        async def async_values(
            cls, settings: Settings = Depends()
        ) -> AsyncIterator[TextSchema]:
            entered[settings.value].set()
            with fail_after(3):
                await entered[3 - settings.value].wait()
            yield TextSchema(f"{cls.__name__}:{settings.value}")

        @rest.query
        @classmethod
        def sync_values(
            cls, settings: Settings = Depends()
        ) -> Iterator[TextSchema]:
            yield TextSchema(f"{cls.__name__}:{settings.value}")

    class CatalogService(GroupService):
        pass

    class First(Facade):
        catalog: CatalogService

        def __init__(self) -> None:
            self.catalog = CatalogService()

    class Second(First):
        pass

    monkeypatch.setattr(
        "fastsprout.modular.implementation.exposure.source_version",
        lambda facade: "1.0" if facade is First else "2.0",
    )
    api = Rest()
    api.include(
        Module(First, Settings(value=1)), Module(Second, Settings(value=2))
    )
    async with TestRest(api.asgi(Boot(api))) as client:
        responses = await gather(
            *(
                client.get(f"/api/{module}/v{version}/catalog/{name}")
                for module, version in (("first", 1), ("second", 2))
                for name in ("async-values", "sync-values")
            )
        )
    assert [response.status_code for response in responses] == [200] * 4
    assert [response.content for response in responses] == [
        b'"CatalogService:1"\n',
        b'"CatalogService:1"\n',
        b'"CatalogService:2"\n',
        b'"CatalogService:2"\n',
    ]


@pytest.mark.asyncio
async def test_class_streams_keep_fastapi_dependencies_and_validation() -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    def offset() -> int:
        return 2

    @rest
    class StreamsService:
        @rest.query
        @classmethod
        async def async_values(
            cls,
            count: Annotated[int, Query(gt=0)],
            background: BackgroundTasks,
            extra: Annotated[int, FastDepends(offset)],
            value: int = Depends(resource),
        ) -> AsyncIterator[int]:
            background.add_task(events.append, "background")
            yield count + extra + value

        @classmethod
        @rest.query
        def sync_values(
            cls,
            count: Annotated[int, Query(gt=0)],
            background: BackgroundTasks,
            extra: Annotated[int, FastDepends(offset)],
            value: int = Depends(resource),
        ) -> Iterator[int]:
            background.add_task(events.append, "background")
            yield count + extra + value

    class Public(Facade):
        streams: StreamsService

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        first = await client.get("/api/public/v0/streams/async-values?count=1")
        second = await client.get("/api/public/v0/streams/sync-values?count=1")
        invalid_first = await client.get(
            "/api/public/v0/streams/async-values?count=0"
        )
        invalid_second = await client.get(
            "/api/public/v0/streams/sync-values?count=0"
        )
        schema = (await client.get("/api/public/v0/openapi.json")).json()

    assert first.content == second.content == b"6\n"
    assert invalid_first.status_code == invalid_second.status_code == 422
    assert events == ["open", "background", "close"] * 2
    first_parameter = schema["paths"]["/streams/async-values"]["get"][
        "parameters"
    ][0]
    second_parameter = schema["paths"]["/streams/sync-values"]["get"][
        "parameters"
    ][0]
    assert first_parameter == second_parameter
    assert first_parameter["name"] == "count"
    assert first_parameter["schema"]["exclusiveMinimum"] == 0


async def disconnect(chunks: list[bytes], send: Send, message: Message) -> None:
    if message["type"] == "http.response.body" and message.get("more_body"):
        chunks.append(message["body"])
        raise OSError("client disconnected")
    await send(message)


async def disconnect_resource(events: list[str]) -> AsyncIterator[int]:
    try:
        yield 3
    finally:
        events.append("dependency closed")


def disconnect_facade(events: list[str]) -> type[Facade]:
    resource = partial(disconnect_resource, events)

    @rest
    class StreamsService:
        @classmethod
        @rest.query
        async def async_values(
            cls, value: int = Depends(resource)
        ) -> AsyncIterator[NumberSchema]:
            try:
                yield NumberSchema(value)
                yield NumberSchema(value + 1)
            finally:
                events.append("generator closed")

        @rest.query
        @classmethod
        def sync_values(
            cls, value: int = Depends(resource)
        ) -> Iterator[NumberSchema]:
            try:
                yield NumberSchema(value)
                yield NumberSchema(value + 1)
            finally:
                events.append("generator closed")

        @staticmethod
        @rest.query
        async def async_static(
            value: int = Depends(resource),
        ) -> AsyncIterator[NumberSchema]:
            try:
                yield NumberSchema(value)
                yield NumberSchema(value + 1)
            finally:
                events.append("generator closed")

        @rest.query
        @staticmethod
        def sync_static(
            value: int = Depends(resource),
        ) -> Iterator[NumberSchema]:
            try:
                yield NumberSchema(value)
                yield NumberSchema(value + 1)
            finally:
                events.append("generator closed")

    class Public(Facade):
        streams: StreamsService

    return Public


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path", ["async-values", "sync-values", "async-static", "sync-static"]
)
async def test_descriptor_stream_disconnect_closes_resources(path: str) -> None:
    events: list[str] = []
    chunks: list[bytes] = []
    api = Rest()
    api.include(Module(disconnect_facade(events)))
    app = api.asgi(Boot(api))

    async def transport(scope: Scope, receive: Receive, send: Send) -> None:
        scope["asgi"] = {"version": "3.0", "spec_version": "2.4"}
        await app(scope, receive, partial(disconnect, chunks, send))

    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=transport), base_url="http://test"
        ) as client,
    ):
        with pytest.raises(ClientDisconnect):
            await client.get(f"/api/public/v0/streams/{path}")

    assert chunks == [b"3\n"]
    assert events == ["generator closed", "dependency closed"]


async def test_static_action_is_exposed_as_a_rest_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    calls: list[str] = []

    def audit() -> None:
        calls.append("audit")

    @rest
    class PricesService:
        @rest.query
        @action(dependencies=[Depends(audit)])
        @staticmethod
        async def calculate(quantity: int) -> int:
            return quantity * 12

    class Catalog(Facade):
        prices: PricesService

    monkeypatch.setattr(
        "fastsprout.modular.implementation.exposure.source_version",
        lambda facade: "1.0",
    )
    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v1/prices/3")

    # then
    assert response.status_code == 200 and response.json() == 36
    assert calls == ["audit"]
