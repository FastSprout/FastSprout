"""A task spawned by a provider can start after its invocation ends."""

import asyncio

from fastsprout.actions import action
from fastsprout.core import Context, Schema


class Request(Schema): ...


async def test_late_child_receives_a_fresh_context() -> None:
    # given
    ready = asyncio.Event()
    child: asyncio.Task[Request] | None = None
    child_context: Request = Context(Request)

    @action
    async def read(value: Request = child_context) -> Request:
        return value

    async def provide() -> Request:
        nonlocal child

        async def run() -> Request:
            await ready.wait()
            return await read()

        child = asyncio.create_task(run())
        return Request()

    parent_context: Request = Context(provide)

    @action
    async def parent(value: Request = parent_context) -> Request:
        return value

    # when
    original = await parent()
    assert child is not None
    ready.set()
    result = await child

    # then
    assert result is not original
