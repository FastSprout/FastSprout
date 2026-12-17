from asyncio import CancelledError, Event, Task, create_task
from collections.abc import AsyncIterator, Callable
from contextlib import nullcontext
from functools import partial, wraps

import pytest
from fastapi import BackgroundTasks
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


def start_later[**P](
    gate: Event,
    tasks: list[Task[None]],
    function: Callable[P, AsyncIterator[int]],
) -> Callable[P, AsyncIterator[int]]:
    @wraps(function)
    async def wrapped(*args: P.args, **kwargs: P.kwargs) -> AsyncIterator[int]:
        async def later() -> None:
            await gate.wait()
            async for _ in function(*args, **kwargs):
                pass

        tasks.append(create_task(later()))
        async for value in function(*args, **kwargs):
            yield value

    return wrapped


@pytest.mark.asyncio
async def test_task_started_by_decorator_closes_its_own_stream() -> None:
    events: list[str] = []
    gate = Event()
    tasks: list[Task[None]] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    @partial(start_later, gate, tasks)
    @rest.query
    async def exposed_values(
        background: BackgroundTasks,
        value: int = Depends(resource),
    ) -> AsyncIterator[int]:
        yield value

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/values")
        gate.set()
        await tasks[0]
        assert events == ["open", "close", "open", "close"]

    assert response.content == b"3\n"


def prefetch[**P](
    events: list[str], function: Callable[P, AsyncIterator[int]]
) -> Callable[P, AsyncIterator[int]]:
    @wraps(function)
    async def wrapped(*args: P.args, **kwargs: P.kwargs) -> AsyncIterator[int]:
        async def consume() -> None:
            async for _ in function(*args, **kwargs):
                pass

        await create_task(consume())
        events.append("prefetch done")
        async for value in function(*args, **kwargs):
            yield value

    return wrapped


@pytest.mark.asyncio
async def test_prefetch_closes_before_decorator_calls_action_again() -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    @partial(prefetch, events)
    @rest.query
    async def exposed_values(
        background: BackgroundTasks,
        value: int = Depends(resource),
    ) -> AsyncIterator[int]:
        yield value

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/values")
        assert events == ["open", "close", "prefetch done", "open", "close"]

    assert response.content == b"3\n"


def trace_stream[**P](
    events: list[str], function: Callable[P, AsyncIterator[int]]
) -> Callable[P, AsyncIterator[int]]:
    @wraps(function)
    async def wrapped(*args: P.args, **kwargs: P.kwargs) -> AsyncIterator[int]:
        events.append("decorator")
        async for value in function(*args, **kwargs):
            yield value

    return wrapped


async def background_work(
    events: list[str], failure: type[RuntimeError | CancelledError] | None
) -> None:
    events.append("background")
    if failure is not None:
        raise failure("background failed")


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [None, RuntimeError, CancelledError])
async def test_decorator_after_rest_keeps_dependencies_for_background(
    failure: type[RuntimeError | CancelledError] | None,
) -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        except (RuntimeError, CancelledError):
            events.append("dependency saw failure")
            raise
        finally:
            events.append("close")

    @partial(trace_stream, events)
    @rest.query
    async def exposed_values(
        background: BackgroundTasks,
        value: int = Depends(resource),
    ) -> AsyncIterator[int]:
        background.add_task(background_work, events, failure)
        yield value

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        with (
            pytest.raises(failure, match="background failed")
            if failure is not None
            else nullcontext()
        ):
            await client.get("/api/public/v0/values")

    assert events == [
        "decorator",
        "open",
        "background",
        *(["dependency saw failure"] if failure is not None else []),
        "close",
    ]


def twice[**P](
    events: list[str], function: Callable[P, AsyncIterator[int]]
) -> Callable[P, AsyncIterator[int]]:
    @wraps(function)
    async def wrapped(*args: P.args, **kwargs: P.kwargs) -> AsyncIterator[int]:
        async for value in function(*args, **kwargs):
            yield value
        events.append("between calls")
        async for value in function(*args, **kwargs):
            yield value

    return wrapped


@pytest.mark.asyncio
async def test_decorator_runs_sequential_action_streams_in_separate_scopes() -> (
    None
):
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    @partial(twice, events)
    @rest.query
    async def exposed_values(
        value: int = Depends(resource),
    ) -> AsyncIterator[int]:
        yield value

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/values")
    assert response.content == b"3\n3\n"
    assert events == ["open", "close", "between calls", "open", "close"]


@pytest.mark.asyncio
async def test_sequential_stream_background_tasks_keep_their_own_resources() -> (
    None
):
    # given
    events: list[str] = []
    seen: list[bool] = []

    async def resource() -> AsyncIterator[dict[str, bool]]:
        value = {"open": True}
        try:
            yield value
        finally:
            value["open"] = False

    def use_resource(value: dict[str, bool]) -> None:
        seen.append(value["open"])

    @partial(twice, events)
    @rest.query
    async def exposed_values(
        background: BackgroundTasks,
        value: dict[str, bool] = Depends(resource),
    ) -> AsyncIterator[int]:
        background.add_task(use_resource, value)
        yield 3

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = exposed_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))

    # when
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        response = await client.get("/api/public/v0/values")

    # then
    assert response.content == b"3\n3\n"
    assert seen == [True, True]
