"""Serve the REST bindings from explicitly included modules."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from contextvars import ContextVar
from functools import partial, wraps
from inspect import isawaitable
from typing import TYPE_CHECKING

from fastapi import FastAPI, Request, Response
from starlette._utils import is_async_callable
from starlette.concurrency import run_in_threadpool
from starlette.routing import BaseRoute

from fastsprout.core.exceptions import FastSproutError
from fastsprout.interfaces.common import (
    ActionScopeable,
    BoundAction,
    ModuleSelection,
)
from fastsprout.interfaces.common.protocols.moduleable import SelectedModule

from .lifespan import bind_lifespan
from .mount import mount_actions
from .openapi import RootFastAPI
from .versioned import mounted_lifespan

if TYPE_CHECKING:
    from ..protocols import Serveable

__all__ = ["REST"]


def default_app() -> RootFastAPI:
    app = RootFastAPI(title="FastSprout API", openapi_url=None)
    app.openapi_url = "/openapi.json"
    return app


class REST(ModuleSelection):
    """Expose actions and API docs under `/api/{module}/v{major}` by default."""

    def __init__(
        self,
        *,
        prefix: str = "/api",
        serve: Serveable | None = None,
        configure: Callable[[FastAPI], None] | None = None,
    ) -> None:
        super().__init__()
        if prefix and not prefix.startswith("/"):
            raise FastSproutError(f"REST prefix must start with /: {prefix!r}")
        self.prefix: str = prefix.rstrip("/")
        self.serve_application = serve
        self.configure = configure
        self.error_handlers: dict[
            type[Exception], Callable[[Request, Exception], Awaitable[Response]]
        ] = {}

    def exception_handler[E: Exception, R: Response | Awaitable[Response]](
        self, error_type: type[E]
    ) -> Callable[[Callable[[E], R]], Callable[[E], R]]:
        """Register a handler that receives the exception."""

        def register(
            handler: Callable[[E], R],
        ) -> Callable[[E], R]:
            @wraps(handler)
            async def dispatch(request: Request, error: Exception) -> Response:
                if not isinstance(error, error_type):
                    raise error
                result = (
                    handler(error)
                    if is_async_callable(handler)
                    else await run_in_threadpool(handler, error)
                )
                return await result if isawaitable(result) else result

            self.error_handlers[error_type] = dispatch
            return handler

        return register

    def configure_app(self, app: RootFastAPI) -> RootFastAPI:
        if self.configure is not None:
            self.configure(app)
        for error, handler in self.error_handlers.items():
            app.add_exception_handler(error, handler)
        return app

    def asgi(
        self,
        boot: ActionScopeable[SelectedModule],
        *,
        factory: Callable[[type[RootFastAPI]], RootFastAPI] | None = None,
    ) -> FastAPI:
        """Create a FastAPI app whose lifespan owns the selected modules."""
        app = self.configure_app(
            default_app() if factory is None else factory(RootFastAPI)
        )

        scoped_mounts = ContextVar[list[BaseRoute]]("rest_mounted_routes")

        @asynccontextmanager
        async def activate(app: FastAPI) -> AsyncIterator[None]:
            async with boot.action_scope(self) as actions:
                mounted: list[BaseRoute] = []
                token = scoped_mounts.set(mounted)
                try:
                    mount_actions(app, actions, self.prefix, mounted)
                    yield
                finally:
                    for route in mounted:
                        if route in app.routes:
                            app.routes.remove(route)
                    mounted.clear()
                    scoped_mounts.reset(token)

        def start_versions(app: FastAPI) -> AbstractAsyncContextManager[None]:
            return mounted_lifespan(scoped_mounts.get(), app)

        bind_lifespan(app.router, start_versions, before=activate)
        return app

    async def run_actions(self, actions: Iterable[BoundAction], /) -> None:
        if self.serve_application is None:
            raise FastSproutError("Use REST.asgi(Boot(api)) for an ASGI server")
        await self.serve_application(
            self.build_asgi(tuple(actions), prefix=self.prefix)
        )

    def build_asgi(
        self, actions: tuple[BoundAction, ...], /, *, prefix: str = ""
    ) -> FastAPI:
        """Build routes relative to the owning network mount."""
        app = self.configure_app(default_app())
        mounted: list[BaseRoute] = []
        mount_actions(app, actions, prefix, mounted)
        bind_lifespan(app.router, partial(mounted_lifespan, mounted))
        return app
