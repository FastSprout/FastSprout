"""A direct action cannot transfer a yield dependency to an existing stream."""

from asyncio import Event, create_task
from collections.abc import AsyncGenerator, AsyncIterator, Iterator
from gc import collect
from weakref import ref

import pytest

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends, FastSproutError
from fastsprout.core.depends.fields import managed_stream
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class ValueSchema(BaseSchema):
    value: int


@pytest.mark.parametrize("field", [False, True])
async def test_returned_stream_rejects_yield_dependency(field: bool) -> None:
    # given
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 1
        finally:
            events.append("close")

    async def values() -> AsyncGenerator[ValueSchema, None]:
        yield ValueSchema(value=1)

    original = values()

    @action
    async def standalone(
        value: int = Depends(resource),
    ) -> AsyncGenerator[ValueSchema, None]:
        assert value == 1
        return original

    @action
    class ValuesService:
        value = Depends(resource)

        @action
        async def read(self) -> AsyncGenerator[ValueSchema, None]:
            assert self.value == 1
            return original

    # when
    with pytest.raises(FastSproutError, match=r"yield.*stream"):
        # pylint: disable-next=unmanaged-yield-stream
        await (ValuesService().read() if field else standalone())

    # then
    assert events == ["open", "close"]
    assert (await anext(original)).value == 1
    await original.aclose()


async def test_consumed_nested_resource_does_not_restrict_returned_stream() -> (
    None
):
    # given
    async def resource() -> AsyncIterator[int]:
        yield 1

    @action
    async def consume(value: int = Depends(resource)) -> int:
        return value

    async def values() -> AsyncGenerator[ValueSchema, None]:
        yield ValueSchema(value=1)

    original = values()

    @action
    async def get_values() -> AsyncGenerator[ValueSchema, None]:
        assert await consume() == 1
        return original

    # when
    result = await get_values()

    # then
    assert result is original
    assert (await anext(result)).value == 1
    await result.aclose()


async def test_nested_stream_without_yield_dependency_keeps_identity() -> None:
    # given
    async def values() -> AsyncGenerator[ValueSchema, None]:
        yield ValueSchema(value=1)

    original = values()

    def value() -> int:
        return 1

    @action
    class ValuesService:
        current = Depends(value)

        @action
        async def inner(self) -> AsyncGenerator[ValueSchema, None]:
            assert self.current == 1
            return original

        @action
        async def outer(self) -> AsyncGenerator[ValueSchema, None]:
            return await self.inner()

    # when
    result = await ValuesService().outer()

    # then
    assert result is original
    assert (await anext(result)).value == 1
    await result.aclose()


async def test_resource_cannot_suppress_the_stream_configuration_error() -> (
    None
):
    # given
    async def resource() -> AsyncIterator[int]:
        try:
            yield 1
        except FastSproutError:
            pass

    async def values() -> AsyncGenerator[ValueSchema, None]:
        yield ValueSchema(value=1)

    original = values()

    @action
    async def get_values(
        value: int = Depends(resource),
    ) -> AsyncGenerator[ValueSchema, None]:
        assert value == 1
        return original

    # when
    with pytest.raises(FastSproutError, match=r"yield.*stream"):
        # pylint: disable-next=unmanaged-yield-stream
        await get_values()

    # then
    await original.aclose()


async def test_sync_yield_dependency_is_rejected_and_closed() -> None:
    # given
    events: list[str] = []

    def resource() -> Iterator[int]:
        try:
            yield 1
        finally:
            events.append("closed")

    async def values() -> AsyncGenerator[ValueSchema, None]:
        yield ValueSchema(value=1)

    original = values()

    @action
    async def get_values(
        value: int = Depends(resource),
    ) -> AsyncGenerator[ValueSchema, None]:
        assert value == 1
        return original

    # when
    with pytest.raises(FastSproutError, match=r"yield.*stream"):
        # pylint: disable-next=unmanaged-yield-stream
        await get_values()

    # then
    assert events == ["closed"]
    assert (await anext(original)).value == 1
    await original.aclose()


async def test_managed_stream_permission_does_not_leak_to_child_task() -> None:
    # given
    async def resource() -> AsyncIterator[int]:
        yield 1

    async def values() -> AsyncGenerator[ValueSchema, None]:
        yield ValueSchema(value=1)

    original = values()

    @action
    async def get_values(
        value: int = Depends(resource),
    ) -> AsyncGenerator[ValueSchema, None]:
        assert value == 1
        return original

    # when
    with managed_stream(get_values):
        # pylint: disable-next=unmanaged-yield-stream
        task = create_task(get_values())
        with pytest.raises(FastSproutError, match=r"yield.*stream"):
            await task

    # then
    assert (await anext(original)).value == 1
    await original.aclose()


async def test_finished_managed_stream_does_not_keep_its_target_alive() -> None:
    # given
    gate = Event()

    @action
    async def get_value() -> ValueSchema:
        return ValueSchema(value=1)

    target = ref(get_value.target)

    async def wait() -> None:
        await gate.wait()

    # when
    with managed_stream(get_value):
        task = create_task(wait())
    del get_value
    collect()

    # then
    assert target() is None
    gate.set()
    await task


async def test_rest_retains_yield_dependency_for_returned_stream() -> None:
    # given
    events: list[str] = []

    async def resource() -> AsyncIterator[list[str]]:
        value = ["open"]
        try:
            yield value
        finally:
            events.append("closed")
            value.clear()

    @rest.query
    async def values(
        value: list[str] = Depends(resource),
    ) -> AsyncIterator[str]:
        async def stream() -> AsyncIterator[str]:
            yield value[0]

        return stream()

    class Catalog(Facade):
        rows = values

    api = Rest()
    api.include(Module(Catalog))

    # when
    async with TestRest(api.asgi(Boot(api))) as client:
        response = await client.get("/api/catalog/v0/rows")

    # then
    assert response.status_code == 200
    assert response.json() == "open"
    assert events == ["closed"]
