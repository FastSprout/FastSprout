from asyncio import CancelledError
from collections.abc import AsyncIterator, Callable
from functools import partial

import pytest
from fastapi import BackgroundTasks
from fastapi.exceptions import FastAPIError
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import Depends as ActionDepends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

from .fixtures import trace_stream, tracked


@pytest.mark.asyncio
async def test_async_generator_dependency_closes_after_background_failure() -> (
    None
):
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        except RuntimeError:
            events.append("dependency saw failure")
            raise
        finally:
            events.append("close")

    def fail() -> None:
        events.append("background")
        raise RuntimeError("background failed")

    @rest.query
    async def exposed_values(
        background: BackgroundTasks,
        value: int = ActionDepends(resource),
    ) -> AsyncIterator[int]:
        background.add_task(fail)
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
        with pytest.raises(RuntimeError, match="background failed"):
            await client.get("/api/public/v0/values")

    assert events == ["open", "background", "dependency saw failure", "close"]


@pytest.mark.asyncio
async def test_async_generator_dependency_closes_after_background_cancellation() -> (
    None
):
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        except CancelledError:
            events.append("dependency saw cancellation")
            raise
        finally:
            events.append("close")

    async def cancel() -> None:
        events.append("background")
        raise CancelledError

    @rest.query
    async def exposed_values(
        background: BackgroundTasks,
        value: int = ActionDepends(resource),
    ) -> AsyncIterator[int]:
        background.add_task(cancel)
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
        with pytest.raises(CancelledError):
            await client.get("/api/public/v0/values")

    assert events == [
        "open",
        "background",
        "dependency saw cancellation",
        "close",
    ]


@pytest.mark.asyncio
async def test_decorator_before_rest_keeps_dependencies_for_background() -> (
    None
):
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        finally:
            events.append("close")

    @rest.query
    @partial(trace_stream, events)
    async def exposed_values(
        background: BackgroundTasks,
        value: int = ActionDepends(resource),
    ) -> AsyncIterator[int]:
        background.add_task(events.append, "background")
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

    assert response.content == b"3\n"
    assert events == ["open", "decorator", "background", "close"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("scheduled_by_inner", "expected"),
    [
        (False, ["inner close", "background"]),
        (True, ["inner job", "background", "inner close"]),
    ],
)
async def test_nested_action_stream_keeps_dependencies_for_its_background(
    scheduled_by_inner: bool, expected: list[str]
) -> None:
    events: list[str] = []

    @rest.query
    async def inner(
        background: BackgroundTasks,
        value: int = ActionDepends(partial(tracked, events, "inner")),
    ) -> AsyncIterator[int]:
        if scheduled_by_inner:
            background.add_task(events.append, "inner job")
        yield value

    @partial(trace_stream, events)
    @rest.query
    async def exposed_values(
        background: BackgroundTasks,
        outer: int = ActionDepends(partial(tracked, events, "outer")),
    ) -> AsyncIterator[int]:
        async for value in inner(background):
            yield value + outer
        background.add_task(events.append, "background")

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

    assert response.content == b"2\n"
    assert events == [
        "decorator",
        "outer open",
        "inner open",
        *expected,
        "outer close",
    ]


@pytest.mark.asyncio
async def test_suppressed_background_failure_matches_fastapi() -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        try:
            yield 3
        except RuntimeError:
            events.append("suppressed")
        finally:
            events.append("closed")

    def fail() -> None:
        raise RuntimeError("background failed")

    @rest.query
    async def exposed_values(
        background: BackgroundTasks,
        value: int = ActionDepends(resource),
    ) -> AsyncIterator[int]:
        background.add_task(fail)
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
        with pytest.raises(FastAPIError, match="Response not awaited"):
            await client.get("/api/public/v0/values")
    assert events == ["suppressed", "closed"]


@pytest.mark.asyncio
async def test_generator_failure_reaches_its_yield_dependency() -> None:
    events: list[str] = []

    async def resource() -> AsyncIterator[int]:
        events.append("open")
        try:
            yield 3
        except RuntimeError:
            events.append("dependency saw failure")
            raise
        finally:
            events.append("close")

    @rest.query
    async def exposed_values(
        value: int = ActionDepends(resource),
    ) -> AsyncIterator[int]:
        yield value
        raise RuntimeError("stream failed")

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
        with pytest.raises(RuntimeError, match="stream failed"):
            await client.get("/api/public/v0/values")

    assert events == ["open", "dependency saw failure", "close"]
