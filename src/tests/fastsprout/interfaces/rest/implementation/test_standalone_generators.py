from asyncio import gather
from collections.abc import AsyncIterator, Callable, Iterator

import pytest
from pydantic_settings import BaseSettings

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class SourceSchema(BaseSchema):
    value: str


class NumberSchema(BaseSchema):
    value: int


@pytest.mark.asyncio
async def test_group_exposes_standalone_sync_generator_without_binding_self() -> (
    None
):
    def values(request: NumberSchema) -> Iterator[NumberSchema]:
        yield request
        yield NumberSchema(value=request.value + 1)

    @rest
    class ReadingsService:
        rows: Callable[[NumberSchema], Iterator[NumberSchema]] = staticmethod(
            values
        )

    class Public(Facade):
        readings: ReadingsService

        def __init__(self) -> None:
            self.readings = ReadingsService()

    module = Module(Public)
    async with module as public:
        assert [
            item.value for item in public.readings.rows(NumberSchema(value=7))
        ] == [7, 8]

    api = Rest()
    api.include(module)
    app = api.asgi(Boot(api))
    app.post("/native")(values)
    async with TestRest(app) as client:
        native = await client.post("/native", json={"value": 7})
        generated = await client.post(
            "/api/public/v0/readings", json={"value": 7}
        )

    assert generated.status_code == native.status_code == 200
    assert generated.content == native.content == b'{"value":7}\n{"value":8}\n'
    assert generated.headers["content-type"] == "application/jsonl"


@pytest.mark.asyncio
async def test_standalone_group_generator_uses_its_own_module() -> None:
    closed: list[str] = []

    class Settings(BaseSettings):
        source: str

    def values(settings: Settings = Depends()) -> Iterator[SourceSchema]:
        try:
            yield SourceSchema(value=settings.source)
            yield SourceSchema(value=settings.source)
        finally:
            closed.append(settings.source)

    @rest
    class ReadingsService:
        rows: Callable[[], Iterator[SourceSchema]] = staticmethod(values)

    class Public(Facade):
        readings: ReadingsService

        def __init__(self) -> None:
            self.readings = ReadingsService()

    class Archive(Public):
        pass

    live = Module(Public, Settings(source="live"))
    archive = Module(Archive, Settings(source="archive"))
    async with live as public, archive as historical:
        suspended = public.readings.rows()
        assert next(suspended).value == "live"
        assert [item.value for item in historical.readings.rows()] == [
            "archive",
            "archive",
        ]
        assert closed == ["archive"]

    assert closed == ["archive", "live"]
    with pytest.raises(FastSproutError, match="closed"):
        next(suspended)

    live_api = Rest()
    archive_api = Rest()
    live_api.include(live)
    archive_api.include(archive)
    async with (
        TestRest(live_api.asgi(Boot(live_api))) as live_client,
        TestRest(archive_api.asgi(Boot(archive_api))) as archive_client,
    ):
        live_result, archive_result = await gather(
            live_client.post("/api/public/v0/readings"),
            archive_client.post("/api/archive/v0/readings"),
        )

    assert live_result.content == b'{"value":"live"}\n{"value":"live"}\n'
    assert (
        archive_result.content == b'{"value":"archive"}\n{"value":"archive"}\n'
    )
    assert sorted(closed) == ["archive", "archive", "live", "live"]


@pytest.mark.asyncio
async def test_standalone_async_group_generator_closes_with_module() -> None:
    closed: list[str] = []

    class Settings(BaseSettings):
        source: str

    async def values(
        settings: Settings = Depends(),
    ) -> AsyncIterator[SourceSchema]:
        try:
            yield SourceSchema(value=settings.source)
            yield SourceSchema(value=settings.source)
        finally:
            closed.append(settings.source)

    @rest
    class ReadingsService:
        rows: Callable[[], AsyncIterator[SourceSchema]] = staticmethod(values)

    class Public(Facade):
        readings: ReadingsService

        def __init__(self) -> None:
            self.readings = ReadingsService()

    async with Module(Public, Settings(source="live")) as public:
        action = public.readings.rows
        suspended = action()
        assert (await anext(suspended)).value == "live"

    assert closed == ["live"]
    with pytest.raises(FastSproutError, match="closed"):
        await anext(action())


@pytest.mark.asyncio
@pytest.mark.parametrize("location", ["facade", "inferred", "group"])
async def test_bound_standalone_async_generator_cannot_be_reexported(
    location: str,
) -> None:
    @rest.query
    async def values() -> AsyncIterator[NumberSchema]:
        yield NumberSchema(value=1)

    class Source(Facade):
        rows: Callable[[], AsyncIterator[NumberSchema]] = staticmethod(values)

    async with Module(Source) as source:

        class Consumer(Facade):
            rows: Callable[[], AsyncIterator[NumberSchema]] = source.rows

        class Inferred(Facade):
            rows = source.rows

        @rest
        class ReadingsService:
            rows: Callable[[], AsyncIterator[NumberSchema]] = source.rows

        class Grouped(Facade):
            readings: ReadingsService

            def __init__(self) -> None:
                self.readings = ReadingsService()

        destination = {
            "facade": Consumer,
            "inferred": Inferred,
            "group": Grouped,
        }[location]
        with pytest.raises(FastSproutError, match="already owned"):
            async with Module(destination):
                pass
