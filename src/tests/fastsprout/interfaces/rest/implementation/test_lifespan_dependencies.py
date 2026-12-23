from collections.abc import AsyncIterator, Awaitable, Callable
from functools import partial
from inspect import signature
from typing import Annotated, cast

import pytest
from fastapi import Depends, FastAPI, Request, Response
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, PositiveInt

from fastsprout.boot import Boot
from fastsprout.core import Depends as ActionDepends
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest


async def tracked[T](
    events: list[str], value: T, enter: str, exit_: str
) -> AsyncIterator[T]:
    events.append(enter)
    try:
        yield value
    finally:
        events.append(exit_)


lifespan_unavailable = pytest.mark.skipif(
    "lifespan" not in str(signature(Depends)),
    reason="FastAPI does not support lifespan-scoped dependencies",
)


@pytest.mark.asyncio
@pytest.mark.parametrize("custom_server", [False, True])
@pytest.mark.parametrize("inherited", [False, True])
@lifespan_unavailable
async def test_versioned_sse_resolves_native_lifespan_dependency(
    custom_server: bool, inherited: bool
) -> None:
    events: list[str] = []

    module_resource = partial(
        tracked, events, True, "module open", "module close"
    )
    resource = partial(tracked, events, 3, "open", "close")
    marker = cast(Callable[..., object], Depends)(resource, scope="lifespan")

    async def rows(value: Annotated[int, marker]) -> AsyncIterator[PositiveInt]:
        yield value

    class Public(Facade):
        events = rest.get("/events", response_class=EventSourceResponse)(rows)

        def __init__(
            self, active: bool = ActionDepends(module_resource)
        ) -> None:
            assert active

    class Inherited(Public):
        pass

    async def serve(app: FastAPI) -> None:
        app.get("/native", response_class=EventSourceResponse)(rows)
        async with TestRest(app) as client:
            native = await client.get("/native")
            module = "inherited" if inherited else "public"
            generated = await client.get(f"/api/{module}/v0/events")
            second = await client.get(f"/api/{module}/v0/events")
            assert events == ["module open", "open", "open"]
        assert (
            generated.status_code
            == second.status_code
            == native.status_code
            == 200
        )
        assert (
            generated.content
            == second.content
            == native.content
            == b"data: 3\n\n"
        )

    api = Rest(serve=serve if custom_server else None)
    api.include(Module(Inherited if inherited else Public))
    boot = Boot(api)
    if custom_server:
        await boot.run()
    else:
        await serve(api.asgi(boot))
    assert events == [
        "module open",
        "open",
        "open",
        "close",
        "close",
        "module close",
    ]


@pytest.mark.asyncio
@lifespan_unavailable
async def test_patch_and_reader_share_native_lifespan_dependency() -> None:
    events: list[str] = []
    used: list[dict[int, int]] = []
    shared = {1: 3}
    open_store = partial(tracked, events, shared, "open", "close")
    marker = cast(Callable[..., object], Depends)(open_store, scope="lifespan")

    class Item(BaseModel):
        value: int

    @rest
    class ItemsService:
        @rest.get("/items/{key}")
        async def read(
            self, key: int, store: Annotated[dict[int, int], marker]
        ) -> Item:
            used.append(store)
            return Item(value=store[key])

        @rest.patch("/items/{key}")
        async def write(
            self, key: int, item: Item, store: Annotated[dict[int, int], marker]
        ) -> Item:
            used.append(store)
            store[key] = item.value
            return item

    class Public(Facade):
        items: ItemsService

        def __init__(self) -> None:
            self.items = ItemsService()

    api = Rest()
    api.include(Module(Public))
    async with TestRest(api.asgi(Boot(api))) as client:
        result = await client.patch("/api/public/v0/items/1", json={"value": 7})
        read = await client.get("/api/public/v0/items/1")
        assert events == ["open"]

    assert result.status_code == read.status_code == 200
    assert result.json() == read.json() == {"value": 7}
    assert len(used) == 2 and all(store is shared for store in used)
    assert events == ["open", "close"]


@pytest.mark.asyncio
@lifespan_unavailable
async def test_failed_version_dependency_unwinds_native_and_module_resources() -> (
    None
):
    events: list[str] = []
    root = partial(tracked, events, True, "root open", "root close")
    version = partial(tracked, events, True, "version open", "version close")
    module = partial(tracked, events, True, "module open", "module close")

    async def fail() -> None:
        events.append("failed")
        raise FastSproutError("dependency startup failed")

    depends = cast(Callable[..., object], Depends)
    root_dep = depends(root, scope="lifespan")
    version_dep = depends(version, scope="lifespan")
    failure = depends(fail, scope="lifespan")

    @rest.query
    async def exposed_health(
        version_ready: Annotated[bool, version_dep],
        rejected: Annotated[None, failure],
    ) -> bool:
        return version_ready and rejected is None

    class Public(Facade):
        def __init__(self, active: bool = ActionDepends(module)) -> None:
            assert active

        health: Callable[..., Awaitable[bool]] = exposed_health

    async def native(ready: Annotated[bool, root_dep]) -> bool:
        return ready

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.get("/native")(native)
    original_routes = app.routes.copy()

    with pytest.raises(FastSproutError, match="dependency startup failed"):
        async with app.router.lifespan_context(app):
            pytest.fail("the server accepted traffic")

    assert app.routes == original_routes
    assert events == [
        "module open",
        "root open",
        "version open",
        "failed",
        "version close",
        "root close",
        "module close",
    ]


@pytest.mark.asyncio
@lifespan_unavailable
async def test_lifespan_dependency_cache_isolated_across_versions_and_restarts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opened: list[int] = []
    closed: list[int] = []

    async def resource() -> AsyncIterator[int]:
        value = len(opened) + 1
        opened.append(value)
        try:
            yield value
        finally:
            closed.append(value)

    marker = cast(Callable[..., object], Depends)(resource, scope="lifespan")

    async def endpoint(value: Annotated[int, marker]) -> int:
        return value

    class First(Facade):
        read = rest.get("/read")(endpoint)

    class Second(Facade):
        read = rest.get("/read")(endpoint)

    monkeypatch.setattr(
        "fastsprout.modular.implementation.exposure.source_version",
        lambda facade: "1.0" if facade is First else "2.0",
    )
    api = Rest()
    api.include(Module(First), Module(Second))
    app = api.asgi(Boot(api))
    app.get("/native")(endpoint)

    paths = ("/native", "/api/first/v1/read", "/api/second/v2/read")
    for start in (1, 4):
        async with TestRest(app) as client:
            results = [(await client.get(path)).json() for path in paths]
            assert set(results) == set(range(start, start + 3))
            assert [
                (await client.get(path)).json() for path in paths
            ] == results
        assert closed[-3:] == list(range(start + 2, start - 1, -1))


@pytest.mark.asyncio
@lifespan_unavailable
async def test_lifespan_dependency_keeps_parent_middleware_request_state() -> (
    None
):
    async def resource() -> AsyncIterator[str]:
        yield "ready"

    marker = cast(Callable[..., object], Depends)(resource, scope="lifespan")

    async def endpoint(request: Request, value: Annotated[str, marker]) -> str:
        request.state.observed = value
        return request.state.sent

    class Public(Facade):
        state = rest.get("/state")(endpoint)

    async def middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request.state.sent = "from middleware"
        response = await call_next(request)
        response.headers["x-observed"] = getattr(request.state, "observed", "")
        return response

    api = Rest()
    api.include(Module(Public))
    app = api.asgi(Boot(api))
    app.get("/native")(endpoint)
    app.middleware("http")(middleware)
    async with TestRest(app) as client:
        native = await client.get("/native")
        generated = await client.get("/api/public/v0/state")

    assert generated.json() == native.json() == "from middleware"
    assert (
        generated.headers["x-observed"]
        == native.headers["x-observed"]
        == "ready"
    )
