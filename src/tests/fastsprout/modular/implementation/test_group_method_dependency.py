"""A group method dependency uses the publicly exposed group."""

from asyncio import Event, Task, create_task, gather
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack

from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.core import DependencyInjector, Depends
from fastsprout.core.depends.providers import provider_scope
from fastsprout.interfaces.common import Binding, declare_action
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    value: str = "default"


async def read_for_receiver(
    this: object, settings: Settings = Depends()
) -> tuple[int, str]:
    return id(this), settings.value


async def indirect_for_receiver(this: object) -> tuple[int, str]:
    return await call()


async def spawn_for_receiver(
    this: object, ready: Event
) -> Task[tuple[int, str]]:
    async def run() -> tuple[int, str]:
        await ready.wait()
        async with AsyncExitStack() as resources:
            with provider_scope(DependencyInjector(), resources):
                return await call()

    return create_task(run())


@action
class ReaderService:
    read = read_for_receiver
    indirect = indirect_for_receiver
    spawn = spawn_for_receiver


class Public(Facade):
    reader: ReaderService


@action
async def call(
    result: tuple[int, str] = Depends(ReaderService.read),
) -> tuple[int, str]:
    return result


async def test_method_dependency_uses_exposed_group() -> None:
    async with Module(Public, Settings(value="owned")) as public:
        assert await public.reader.indirect() == (id(public.reader), "owned")


@action
async def read_both(
    first: ReaderService, second: ReaderService
) -> list[tuple[int, str]]:
    return [await first.indirect(), await second.indirect()]


async def test_method_dependency_uses_each_receiver_in_one_invocation() -> None:
    # given
    class Readers(Facade):
        first: ReaderService = ReaderService()
        second: ReaderService = ReaderService()

    async with Module(Readers, Settings(value="owned")) as readers:
        # when
        result = await read_both(readers.first, readers.second)

        # then
        assert result == [
            (id(readers.first), "owned"),
            (id(readers.second), "owned"),
        ]


events: list[str] = []


async def resource() -> AsyncIterator[int]:
    events.append("open")
    try:
        yield 7
    finally:
        events.append("close")


@action
class ItemsService:
    calls = 0

    @action
    async def read(self, token: int = Depends(resource)) -> tuple[int, int]:
        self.calls += 1
        return id(self), token

    @action
    async def indirect(self) -> tuple[tuple[int, int], tuple[int, int]]:
        return await call_twice()


@action
async def call_twice(
    first: tuple[int, int] = Depends(ItemsService.read),
    second: tuple[int, int] = Depends(ItemsService.read),
) -> tuple[tuple[int, int], tuple[int, int]]:
    return first, second


@action
async def both(
    first: ItemsService, second: ItemsService
) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    return [await first.indirect(), await second.indirect()]


async def test_receivers_keep_shared_independent_resources() -> None:
    # given
    events.clear()

    class Inventory(Facade):
        first: ItemsService = ItemsService()
        second: ItemsService = ItemsService()

    # when
    async with Module(Inventory) as inventory:
        result = await both(inventory.first, inventory.second)

        # then
        assert result == [
            ((id(inventory.first), 7), (id(inventory.first), 7)),
            ((id(inventory.second), 7), (id(inventory.second), 7)),
        ]
        assert inventory.first.calls == inventory.second.calls == 1
        assert events == ["open", "close"]


async def test_concurrent_modules_keep_their_own_receiver() -> None:
    # given
    class Left(Facade):
        reader: ReaderService = ReaderService()

    class Right(Facade):
        reader: ReaderService = ReaderService()

    async with (
        Module(Left, Settings(value="left")) as left,
        Module(Right, Settings(value="right")) as right,
    ):
        # when
        left_result, right_result = await gather(
            left.reader.indirect(), right.reader.indirect()
        )

        # then
        assert left_result == (id(left.reader), "left")
        assert right_result == (id(right.reader), "right")


async def test_unowned_method_dependency_keeps_default_construction() -> None:
    # when
    _, value = await call()

    # then
    assert value == "default"


async def test_new_provider_does_not_inherit_a_closed_group() -> None:
    # given
    ready = Event()
    async with Module(Public, Settings(value="owned")) as public:
        old = public.reader
        task = await old.spawn(ready)

    # when
    ready.set()
    identity, value = await task

    # then
    assert identity != id(old)
    assert value == "default"


async def test_stream_keeps_its_receiver_for_method_dependencies() -> None:
    # given
    class Streams:
        async def read(self) -> int:
            return id(self)

        async def values(self) -> AsyncIterator[int]:
            yield await call_stream()

    declare_action(Streams, Binding())

    @action
    async def call_stream(value: int = Depends(Streams.read)) -> int:
        return value

    class PublicStreams(Facade):
        streams: Streams = Streams()

    async with Module(PublicStreams) as public:
        # when
        actual = [value async for value in public.streams.values()]

        # then
        assert actual == [id(public.streams)]
