from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import nullcontext
from functools import partial
from typing import Annotated

import pytest
from fastapi import BackgroundTasks, Depends
from httpx import ASGITransport, AsyncClient

import fastsprout.interfaces.rest.implementation.stream as stream_implementation
from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import Depends as ActionDepends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module

from .stream_background.fixtures import trace_stream


async def test_response_stream_allows_generator_to_handle_error() -> None:
    events: list[str] = []

    async def stream() -> AsyncIterator[object]:
        try:
            yield 1
        except RuntimeError:
            events.append("handled")
        finally:
            events.append("closed")

    async with stream_implementation.response_stream(stream()) as values:
        assert await anext(values) == 1
        raise RuntimeError("disconnect")

    assert events == ["handled", "closed"]


def request_background(
    events: list[str], fails: bool
) -> Callable[[BackgroundTasks], Awaitable[None]]:
    resource: list[str] = ["active"]

    async def open_resource() -> AsyncIterator[list[str]]:
        try:
            yield resource
        except RuntimeError:
            events.append("resource saw failure")
            raise
        finally:
            resource.clear()
            events.append("closed")

    @action
    async def schedule(
        tasks: BackgroundTasks, value: list[str] = ActionDepends(open_resource)
    ) -> None:
        tasks.add_task(report, events, fails, value)

    async def dependency(tasks: BackgroundTasks) -> None:
        await schedule(tasks)

    return dependency


@pytest.mark.asyncio
@pytest.mark.parametrize("global_dependency", [False, True])
@pytest.mark.parametrize("path", ["values", "stream"])
@pytest.mark.parametrize("fails", [False, True])
async def test_dependency_can_schedule_work_using_action_resource(
    global_dependency: bool, path: str, fails: bool
) -> None:
    events: list[str] = []
    dependency = request_background(events, fails)
    dependencies = [Depends(dependency)]
    local = [] if global_dependency else dependencies

    @rest.query(dependencies=local)
    async def read_values() -> int:
        events.append("response")
        return 7

    @rest.query(dependencies=local)
    async def stream_values() -> AsyncIterator[int]:
        events.append("response")
        yield 7

    class Public(Facade):
        values: Callable[[], Awaitable[int]] = read_values
        stream: Callable[[], AsyncIterator[int]] = stream_values

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    if global_dependency:
        app.router.dependencies.extend(dependencies)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        response = await client.get(f"/api/public/v0/{path}")

    assert response.json() == 7
    assert events == [
        "response",
        "active",
        *(["resource saw failure"] if fails else []),
        "closed",
    ]


def report(events: list[str], fails: bool, value: list[str]) -> None:
    events.extend(value)
    if fails:
        raise RuntimeError("background failed")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("fails", "cleanup"), [(False, []), (True, ["resource saw failure"])]
)
async def test_dependency_can_schedule_work_using_stream_resource(
    fails: bool, cleanup: list[str]
) -> None:
    events: list[str] = []
    resource: list[str] = ["active"]

    async def open_resource() -> AsyncIterator[list[str]]:
        try:
            yield resource
        except RuntimeError:
            events.append("resource saw failure")
            raise
        finally:
            resource.clear()

    async def scheduler(
        tasks: BackgroundTasks,
    ) -> Callable[[list[str]], None]:
        return lambda value: tasks.add_task(report, events, fails, value)

    @partial(trace_stream, events)
    @rest.query
    async def stream_values(
        schedule: Annotated[Callable[[list[str]], None], Depends(scheduler)],
        value: list[str] = ActionDepends(open_resource),
    ) -> AsyncIterator[int]:
        schedule(value)
        yield len(value)

    class Public(Facade):
        values: Callable[..., AsyncIterator[int]] = stream_values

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
            pytest.raises(RuntimeError, match="background failed")
            if fails
            else nullcontext()
        ):
            response = await client.get("/api/public/v0/values")
            assert response.content == b"1\n"

    assert events == ["decorator", "active", *cleanup]
    assert resource == []
