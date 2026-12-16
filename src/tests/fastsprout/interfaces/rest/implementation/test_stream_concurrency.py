from asyncio import Barrier
from collections.abc import AsyncIterator, Callable

import anyio
import pytest
from fastapi import BackgroundTasks
from httpx import ASGITransport, AsyncClient

from fastsprout.boot import Boot
from fastsprout.core import Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@pytest.mark.asyncio
async def test_concurrent_streams_keep_separate_resources_until_background() -> (
    None
):
    ready = Barrier(2)
    active: set[int] = set()
    opened: list[int] = []
    seen: list[tuple[int, bool]] = []
    responses: list[int] = []

    async def resource() -> AsyncIterator[int]:
        identity = len(opened)
        opened.append(identity)
        active.add(identity)
        try:
            yield identity
        finally:
            active.remove(identity)

    def background(identity: int) -> None:
        seen.append((identity, identity in active))

    @rest.query
    async def exposed_values(
        tasks: BackgroundTasks,
        identity: int = Depends(resource),
    ) -> AsyncIterator[int]:
        tasks.add_task(background, identity)
        with anyio.fail_after(2):
            await ready.wait()
        yield identity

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
        anyio.create_task_group() as tasks,
    ):

        async def request() -> None:
            response = await client.get("/api/public/v0/values")
            assert response.status_code == 200
            responses.append(int(response.text))

        tasks.start_soon(request)
        tasks.start_soon(request)

    assert sorted(responses) == [0, 1]
    assert sorted(seen) == [(0, True), (1, True)]
    assert not active
