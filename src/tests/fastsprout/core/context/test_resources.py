import asyncio
from collections.abc import AsyncGenerator, Generator

import pytest

from fastsprout.actions import action
from fastsprout.core import Context, FastSproutError, Schema
from fastsprout.modular import Facade, Module


class Request(Schema): ...


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_context_resource_closes_after_action(asynchronous: bool) -> None:
    # given
    events: list[str] = []
    request = Request()

    def resource() -> Generator[Request, None, None]:
        events.append("open")
        try:
            yield request
        finally:
            events.append("close")

    async def async_resource() -> AsyncGenerator[Request, None]:
        events.append("open")
        try:
            yield request
        finally:
            events.append("close")

    default: Request = Context(async_resource if asynchronous else resource)

    @action
    async def read(value: Request = default) -> Request:
        assert events == ["open"]
        return value

    # when
    result = await read()

    # then
    assert result is request
    assert events == ["open", "close"]


@pytest.mark.parametrize(
    "error_type", [FastSproutError, asyncio.CancelledError]
)
async def test_context_resource_receives_failure(
    error_type: type[BaseException],
) -> None:
    # given
    seen: list[BaseException] = []
    started = asyncio.Event()
    release = asyncio.Event()

    async def resource() -> AsyncGenerator[Request, None]:
        try:
            yield Request()
        except BaseException as error:
            seen.append(error)
            raise

    default: Request = Context(resource)

    @action
    async def read(value: Request = default) -> None:
        assert isinstance(value, Request)
        started.set()
        await release.wait()
        raise error_type("failure")

    # when
    task = asyncio.create_task(read())
    await started.wait()
    if error_type is asyncio.CancelledError:
        task.cancel()
    release.set()
    with pytest.raises(error_type) as caught:
        await task

    # then
    assert seen == [caught.value]


async def test_context_resource_receives_module_startup_failure() -> None:
    # given
    seen: list[BaseException] = []

    async def resource() -> AsyncGenerator[Request, None]:
        try:
            yield Request()
        except BaseException as error:
            seen.append(error)
            raise

    default: Request = Context(resource)

    class Broken(Facade):
        def __init__(self, value: Request = default) -> None:
            raise FastSproutError("startup failed")

    # when
    with pytest.raises(FastSproutError, match="startup failed") as caught:
        async with Module(Broken):
            pass

    # then
    assert seen == [caught.value]
