import builtins
from functools import lru_cache
from threading import get_ident

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic_settings import BaseSettings

from fastsprout.boot import Boot
from fastsprout.core import BaseSchema, Depends
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


class ThreadSchema(BaseSchema):
    identifier: int


class ValueSchema(BaseSchema):
    value: str


@pytest.mark.asyncio
@pytest.mark.parametrize("explicit", [False, True])
async def test_cached_sync_action_runs_off_loop(explicit: bool) -> None:
    event_loop_thread = get_ident()
    calls: list[int] = []

    @rest
    class WorkersService:
        @lru_cache(maxsize=1)  # noqa: B019 - scoped test class and instance.
        def thread(self) -> ThreadSchema:
            calls.append(get_ident())
            return ThreadSchema(identifier=calls[-1])

        if explicit:
            thread = rest.query(thread)

    class Public(Facade):
        workers: WorkersService

        def __init__(self) -> None:
            self.workers = WorkersService()

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        method = "GET" if explicit else "POST"
        first = await client.request(method, "/api/public/v0/workers")
        repeated = await client.request(method, "/api/public/v0/workers")

    assert first.status_code == repeated.status_code == 200
    assert first.json() == repeated.json()
    assert first.json()["identifier"] != event_loop_thread
    assert calls == [first.json()["identifier"]]


@pytest.mark.asyncio
async def test_reused_sync_method_uses_module_settings() -> None:
    # given
    class Settings(BaseSettings):
        value: str = "default"

    class Source:
        def list(
            this: object,  # noqa: N805  # Python allows receiver names other than self.
            settings: Settings = Depends(),
        ) -> builtins.list[ValueSchema]:
            return [ValueSchema(value=settings.value)]

    @rest
    class CatalogService:
        list = Source.list

    class Public(Facade):
        catalog: CatalogService

    api = Rest()
    api.include(Module(Public, Settings(value="configured")))
    app = api.asgi(Boot(api))

    # when
    async with TestRest(app) as client:
        result = await client.post("/api/public/v0/catalog")

    # then
    assert result.status_code == 200
    assert result.json() == [{"value": "configured"}]
