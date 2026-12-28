"""One worker owns all its mounted applications and native listeners."""

import asyncio
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from typing import cast

import pytest
from starlette.applications import Starlette

from fastsprout.boot import Boot
from fastsprout.boot.server import worker_group
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.cli import CLI
from fastsprout.interfaces.common import (
    BoundAction,
    Console,
    Network,
    NetworkSettings,
)
from fastsprout.interfaces.common.protocols.network import HTTPMountable
from fastsprout.interfaces.rest import REST, FastAPI, Request, rest
from fastsprout.interfaces.tui import TUI
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestClient


class ResultSchema(BaseSchema):
    value: int


@rest.query
async def item() -> ResultSchema:
    return ResultSchema(value=42)


class Public(Facade):
    item = item


class Site:
    def __init__(self, prefix: str, events: list[str]) -> None:
        self.prefix = prefix
        self.events = events

    def build_asgi(self, actions: tuple[BoundAction, ...]) -> FastAPI:
        @asynccontextmanager
        async def lifespan(app: FastAPI) -> AsyncIterator[dict[str, str]]:
            self.events.append("start")
            try:
                yield {"title": "Welcome"}
            finally:
                self.events.append("stop")

        app = FastAPI(lifespan=lifespan)

        async def home(request: Request) -> str:
            return str(request.state.title)

        app.add_api_route("/", home)
        return app


class Listener:
    def __init__(
        self, port: int, events: list[str], *, fail: bool = False
    ) -> None:
        self.port = port
        self.events = events
        self.fail = fail

    @asynccontextmanager
    async def listen(
        self, actions: tuple[BoundAction, ...]
    ) -> AsyncIterator[None]:
        if self.fail:
            raise OSError("address in use")
        self.events.append("listen")
        try:
            yield
        finally:
            self.events.append("close")


class TestNetwork:
    @pytest.mark.asyncio
    async def test_console_and_network_share_one_activation(self) -> None:
        # given
        started = asyncio.Event()
        stopped = asyncio.Event()
        seen: list[BoundAction] = []

        class Command(CLI):
            async def run_actions(
                self, actions: Iterable[BoundAction], /
            ) -> None:
                seen.extend(actions)
                started.set()
                try:
                    await asyncio.Event().wait()
                finally:
                    stopped.set()

        console = Console(Command(args=["item"]), TUI())
        network = Network(REST())
        boot = Boot(console, network, modules=(Module(Public),))

        # when
        async with boot.action_scope(network) as actions:
            await asyncio.wait_for(started.wait(), timeout=3)
            assert seen and seen[0] is actions[0]

        # then
        assert stopped.is_set()
        assert not console.modules and not network.modules

    def test_namespace_needs_group(self) -> None:
        with pytest.raises(FastSproutError, match="shared namespaces"):
            Boot(REST(), modules=(Module.from_namespace(__name__),))

    def test_root_fallback_and_shutdown(self) -> None:
        # given
        events: list[str] = []
        network = Network(
            Site("/", events),
            REST(),
            REST(prefix="/preview"),
            Listener(50051, events),
        )
        network.include(Module(Public))
        app = network.asgi(Boot(network))

        # when
        with TestClient(app) as client:
            assert client.get("/").json() == "Welcome"
            assert client.get("/api/public/v0/openapi.json").status_code == 200
            assert client.get("/preview/public/v0/item").json() == {"value": 42}
            assert events == ["start", "listen"]

        # then
        assert events == ["start", "listen", "close", "stop"]
        assert not app.routes

    def test_failed_listener_unwinds_worker(self) -> None:
        # given
        events: list[str] = []
        network = Network(
            Site("/", events),
            Listener(1234, events),
            Listener(1235, events, fail=True),
        )
        app = network.asgi(Boot(network))

        # when
        with pytest.raises(OSError, match="address in use"), TestClient(app):
            pass

        # then
        assert events == ["start", "listen", "close", "stop"]
        assert not app.routes

    def test_duplicate_lifespan_state(self) -> None:
        # given
        events: list[str] = []
        network = Network(Site("/a", events), Site("/b", events))

        # when
        with (
            pytest.raises(FastSproutError, match="lifespan state"),
            TestClient(network.asgi(Boot(network))),
        ):
            pass

        # then
        assert events == ["start", "start", "stop", "stop"]

    @pytest.mark.asyncio
    async def test_embedded_server(self) -> None:
        # given
        events: list[str] = []

        async def serve(app: Starlette) -> None:
            async with app.router.lifespan_context(app):
                events.append("serve")

        # when
        await Boot(Network(Site("/", events), serve=serve)).run()

        # then
        assert events == ["start", "serve", "stop"]

    @pytest.mark.asyncio
    async def test_missing_server(self) -> None:
        with pytest.raises(FastSproutError, match="supply serve"):
            await Network(REST()).run_actions(())

    @pytest.mark.parametrize("path", ["/api/", "/api/v1", "/{name}", "/a//b"])
    def test_conflicting_prefix(self, path: str) -> None:
        with pytest.raises(FastSproutError, match="prefix"):
            Network(REST(), REST(prefix=path))

    def test_invalid_selection(self) -> None:
        # given
        api = REST()
        api.include(Module.from_namespace(__name__))

        # when
        # then
        with pytest.raises(FastSproutError, match=r"Network\.include"):
            Network(api)
        with pytest.raises(FastSproutError, match="Unsupported"):
            Network(cast(HTTPMountable, object()))
        with pytest.raises(FastSproutError, match="requires an HTTP"):
            Network()
        with pytest.raises(FastSproutError, match="one group"):
            worker_group(Boot(Network(REST()), Network(REST())))

    @pytest.mark.parametrize("port", [0, 65536, 50051])
    def test_invalid_port(self, port: int) -> None:
        with pytest.raises(FastSproutError, match="listener port"):
            Network(REST(), Listener(50051, []), Listener(port, []))

    def test_port_conflict_before_gunicorn(self) -> None:
        # given
        settings = NetworkSettings(bind="127.0.0.1:8000", workers=1)
        network = Network(REST(), Listener(8000, []), settings=settings)

        # when
        # then
        with pytest.raises(FastSproutError, match="share a port"):
            network.start_workers("factory", dict, shared=False)
        with pytest.raises(FastSproutError, match="one worker"):
            Network(REST(), settings=NetworkSettings(workers=2)).start_workers(
                "factory", dict, shared=True
            )

    def test_worker_binding(self) -> None:
        # given
        network = Network(REST(), Listener(8000, []))

        # when
        network.validate_bind("unix:/tmp/api.sock", 1)
        network.validate_bind("[::1]:8090", 1)
        Network(REST()).validate_bind("localhost", 2)

        # then
        with pytest.raises(FastSproutError, match="share a port"):
            network.validate_bind("localhost", 1)
        with pytest.raises(FastSproutError, match="Invalid HTTP"):
            network.validate_bind("localhost:bad", 1)
        with pytest.raises(FastSproutError, match="one Gunicorn worker"):
            network.validate_bind("localhost:8090", 2)
