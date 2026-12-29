"""Compose ASGI mounts and native listeners within one worker."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from contextlib import (
    AbstractAsyncContextManager,
    AsyncExitStack,
    asynccontextmanager,
    nullcontext,
)
from urllib.parse import urlsplit

from starlette.applications import Starlette
from starlette.routing import Mount

from fastsprout.core import FastSproutError

from ..declaration import BoundAction
from ..protocols.adapterable import ActionAdapterable, ActionScopeable
from ..protocols.moduleable import SelectedModule
from ..protocols.network import HTTPMountable, Listenable
from .selection import ModuleSelection
from .server import NetworkSettings, server_settings, start_gunicorn

__all__ = ["Network"]


def http_port(bind: str) -> int:
    try:
        port = urlsplit("//" + bind.removeprefix("tcp://")).port
    except ValueError as error:
        raise FastSproutError(f"Invalid HTTP bind: {bind}") from error
    return 8000 if port is None else port


class Network(ModuleSelection):
    """Share one module selection across HTTP applications and native listeners."""

    def __init__(
        self,
        *interfaces: HTTPMountable | Listenable,
        settings: NetworkSettings | None = None,
        before_start: Callable[[], None] | None = None,
        serve: Callable[[Starlette], Awaitable[None]] | None = None,
    ) -> None:
        super().__init__()
        self.settings = settings
        self.before_start = before_start
        self.serve = serve
        self.mounts: dict[str, HTTPMountable] = {}
        self.listeners: dict[int, Listenable] = {}
        for interface in interfaces:
            self.register(interface)
        if "" in self.mounts:
            self.mounts[""] = self.mounts.pop("")
        if not interfaces:
            raise FastSproutError(
                "Network requires an HTTP application or native listener"
            )

    @property
    def requires_workers(self) -> bool:
        return bool(self.mounts)

    def register(self, interface: HTTPMountable | Listenable) -> None:
        if isinstance(interface, ActionAdapterable) and interface.modules:
            raise FastSproutError(
                "Select shared modules with Network.include()"
            )
        if isinstance(interface, HTTPMountable):
            self.add_mount(interface)
        elif isinstance(interface, Listenable):
            self.add_listener(interface)
        else:
            raise FastSproutError(
                f"Unsupported network interface: {type(interface).__name__}"
            )

    def add_listener(self, interface: Listenable) -> None:
        port = interface.port
        if (
            type(port) is not int
            or not 1 <= port <= 65535
            or port in self.listeners
        ):
            raise FastSproutError(
                f"Invalid or duplicate listener port: {port!r}"
            )
        self.listeners[port] = interface

    def add_mount(self, interface: HTTPMountable) -> None:
        path = interface.prefix.rstrip("/")
        if path and (
            not path.startswith("/")
            or any(
                part in {"", ".", ".."} or set(part) & set("{}?#")
                for part in path[1:].split("/")
            )
        ):
            raise FastSproutError(f"Invalid network prefix: {path!r}")
        for other in self.mounts:
            if (
                path == other
                or (other and path.startswith(other + "/"))
                or (path and other.startswith(path + "/"))
            ):
                raise FastSproutError(
                    f"Conflicting network prefixes: {other!r} and {path!r}"
                )
        self.mounts[path] = interface

    def select_interfaces(self) -> tuple["Network"]:
        return (self,)

    def start_workers(
        self,
        factory: str,
        environment: Callable[[], dict[str, str]],
        *,
        shared: bool,
    ) -> None:
        settings = self.settings or server_settings()
        self.validate_bind(settings.bind, settings.workers)
        if shared and settings.workers != 1:
            raise FastSproutError("Shared interface groups require one worker")
        if self.before_start is not None:
            self.before_start()
        start_gunicorn(settings, factory, environment())

    def validate_bind(self, bind: str, workers: int) -> None:
        if not self.listeners:
            return
        if workers != 1:
            raise FastSproutError(
                "Native listeners require one Gunicorn worker"
            )
        if bind.startswith(("unix:", "fd://")):
            return
        if http_port(bind) in self.listeners:
            raise FastSproutError(
                f"HTTP and native listeners share a port: {bind}"
            )

    def asgi(self, boot: ActionScopeable[SelectedModule]) -> Starlette:
        """Create a worker application. Activation starts with its lifespan."""
        return self.application(lambda: boot.action_scope(self))

    async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
        bound = tuple(actions)
        if self.mounts:
            if self.serve is None:
                raise FastSproutError(
                    "Start Network with fastsprout boot run or supply serve"
                )
            await self.serve(self.application(lambda: nullcontext(bound)))
            return
        if self.before_start is not None:
            self.before_start()
        async with AsyncExitStack() as stack:
            await self.start_listeners(stack, bound)
            await asyncio.Future[None]()

    async def start_listeners(
        self, stack: AsyncExitStack, actions: tuple[BoundAction, ...]
    ) -> None:
        for listener in self.listeners.values():
            await stack.enter_async_context(listener.listen(actions))

    def application(
        self,
        scope: Callable[
            [], AbstractAsyncContextManager[tuple[BoundAction, ...]]
        ],
    ) -> Starlette:
        @asynccontextmanager
        async def lifespan(app: Starlette) -> AsyncIterator[dict[str, object]]:
            async with scope() as actions, AsyncExitStack() as stack:
                state: dict[str, object] = {}
                for path, interface in self.mounts.items():
                    child = interface.build_asgi(actions)
                    route = Mount(path, app=child)
                    app.routes.append(route)
                    stack.callback(app.routes.remove, route)
                    values = await stack.enter_async_context(
                        child.router.lifespan_context(child)
                    )
                    values = values or {}
                    if state.keys() & values.keys():
                        raise FastSproutError(
                            f"Duplicate ASGI lifespan state at {path!r}"
                        )
                    state.update(values)
                await self.start_listeners(stack, actions)
                yield state

        return Starlette(lifespan=lifespan)
