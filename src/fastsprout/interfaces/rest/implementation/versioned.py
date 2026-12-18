"""Versioned FastAPI application configuration."""

from collections.abc import AsyncIterator, Mapping
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.routing import APIRouter
from starlette.middleware.errors import ServerErrorMiddleware
from starlette.routing import BaseRoute, Mount
from starlette.types import ASGIApp, Receive, Scope, Send

from fastsprout.core.exceptions import FastSproutError

from .openapi import (
    COPIED_OPENAPI_METADATA,
    LIVE_DOCS_METADATA,
    OPENAPI_METADATA,
    ExceptionHandlers,
    copy_openapi_metadata,
    refresh_openapi_metadata,
    snapshot_openapi_metadata,
    versioned_openapi,
)
from .query_overrides import (
    VALIDATION_ERRORS,
    QueryOverrides,
    query_markers,
    validation_handlers,
)
from .refresh_docs import refresh_documentation
from .request_scope import (
    ParentFallbackError,
    delegated_fallback,
    preserve_fallback_errors,
    relay_fallback_error,
    serve_mounted,
)
from .stream import response_resources

__all__ = ["VersionedFastAPI", "VersionedRouter", "mounted_lifespan"]

INHERITED_ATTRIBUTES = LIVE_DOCS_METADATA | {
    "dependency_overrides",
    "extra",
    "state",
}


class MissingApplicationAttributeError(FastSproutError, AttributeError):
    """An optional application attribute is absent."""


class VersionedRouter(APIRouter):
    def __init__(self, app: FastAPI, parent: FastAPI) -> None:
        provider = parent.router.dependency_overrides_provider
        super().__init__(
            routes=app.routes,
            tags=parent.router.tags,
            route_class=parent.router.route_class,
            default=delegated_fallback(parent),
            dependency_overrides_provider=QueryOverrides(provider)
            if provider
            else None,
            dependencies=[
                Depends(response_resources),
                *parent.router.dependencies,
            ],
            default_response_class=parent.router.default_response_class,
            responses=parent.router.responses,
            callbacks=parent.router.callbacks,
            deprecated=parent.router.deprecated,
            include_in_schema=parent.router.include_in_schema,
            strict_content_type=parent.router.strict_content_type,
            generate_unique_id_function=parent.router.generate_unique_id_function,
        )
        self.parent = parent
        # Read redirects from the parent until a version sets its own value.
        del self.redirect_slashes
        if (limit := getattr(parent.router, "max_body_size", None)) is not None:
            vars(self)["max_body_size"] = limit

    def __getattr__(self, name: str) -> bool:
        if name == "redirect_slashes":
            return self.parent.router.redirect_slashes
        raise MissingApplicationAttributeError(name)


class VersionedFastAPI(FastAPI):
    exception_handlers: ExceptionHandlers
    lifespan_state: Mapping[str, object] | None = None

    @asynccontextmanager
    async def mounted_lifespan(self) -> AsyncIterator[None]:
        # A mount has no ASGI lifespan of its own. Use FastAPI's native order.
        async with AsyncExitStack() as stack:
            setup = getattr(self.router, "_lifespan_dependencies", None)
            solved = (
                await stack.enter_async_context(setup(self))
                if setup is not None
                else None
            )
            state = await stack.enter_async_context(
                self.router.lifespan_context(self)
            )
            self.lifespan_state = {**(state or {}), **(solved or {})}
            try:
                yield
            finally:
                self.lifespan_state = None

    async def __call__(
        self, scope: Scope, receive: Receive, send: Send
    ) -> None:
        token = query_markers.set({})
        try:
            await serve_mounted(
                super().__call__,
                scope,
                receive,
                send,
                self.lifespan_state or {},
            )
        finally:
            query_markers.reset(token)

    def __getattr__(self, name: str) -> object:
        if (
            name in INHERITED_ATTRIBUTES
            and "parent_app" in vars(self)
            and not vars(self).get(f"{name}_deleted")
        ):
            # A custom OpenAPI callback can redirect parent reads to this app.
            return object.__getattribute__(self.parent_app, name)
        raise MissingApplicationAttributeError(name)

    def __delattr__(self, name: str) -> None:
        if name in {"extra", "state"}:
            getattr(self, name)
            vars(self).pop(name, None)
            vars(self)[f"{name}_deleted"] = True
        else:
            super().__delattr__(name)

    def __setattr__(self, name: str, value: object) -> None:
        if name == "dependency_overrides" and "parent_app" in vars(self):
            setattr(self.parent_app, name, value)
            return
        if name == "debug" and "debug_overridden" in self.__dict__:
            self.__dict__["debug_overridden"] = True
        if (
            name == "servers" or name in OPENAPI_METADATA
        ) and "metadata_overrides" in self.__dict__:
            self.metadata_overrides.add(name)
        super().__setattr__(name, value)

    def openapi(self) -> dict[str, object]:
        self.sync_metadata()
        if self.middleware_stack is None:
            self.sync_debug()
            self.sync_documentation()
        return versioned_openapi(self.parent_app, self)

    def inherit_handlers(self, parent: FastAPI) -> None:
        self.parent_app = parent
        for name in INHERITED_ATTRIBUTES:
            vars(self).pop(name, None)
        self.exception_handlers = parent.exception_handlers.copy()
        self.inherited_handlers: ExceptionHandlers = (
            self.exception_handlers.copy()
        )
        self.documented_handlers: ExceptionHandlers = (
            self.exception_handlers.copy()
        )
        self.documented_debug: bool = self.debug
        self.debug_overridden = False
        self.metadata_overrides: set[str] = set()
        self.inherited_metadata: dict[str, tuple[object, object]] = {}
        for name in COPIED_OPENAPI_METADATA:
            value = getattr(self, name)
            self.inherited_metadata[name] = snapshot_openapi_metadata(value)
            super().__setattr__(name, copy_openapi_metadata(value))

    def sync_configuration(self) -> None:
        self.sync_debug()
        self.sync_metadata()

    def sync_debug(self) -> None:
        if not self.debug_overridden:
            super().__setattr__("debug", self.parent_app.debug)

    def sync_metadata(self) -> None:
        for name in (*OPENAPI_METADATA, "servers"):
            if name in LIVE_DOCS_METADATA or name in self.metadata_overrides:
                continue
            value = getattr(self.parent_app, name)
            if previous := self.inherited_metadata.get(name):
                if not refresh_openapi_metadata(
                    getattr(self, name), value, previous
                ):
                    continue
                self.inherited_metadata[name] = snapshot_openapi_metadata(value)
                value = copy_openapi_metadata(value)
            super().__setattr__(name, value)

    def handlers_changed(self) -> bool:
        return (
            self.exception_handlers.keys() != self.documented_handlers.keys()
            or any(
                self.documented_handlers[key] is not value
                for key, value in self.exception_handlers.items()
            )
        )

    def sync_documentation(self) -> None:
        self.sync_handlers()
        if self.handlers_changed() or self.debug != self.documented_debug:
            refresh_documentation(self)
            self.documented_handlers = self.exception_handlers.copy()
            self.documented_debug = self.debug

    def sync_handlers(self) -> None:
        parent_handlers = getattr(
            self.parent_app,
            "mounted_exception_handlers",
            self.parent_app.exception_handlers,
        )
        local_handlers = {
            key: value
            for key, value in self.exception_handlers.items()
            if self.inherited_handlers.get(key) is not value
        }
        removed = self.inherited_handlers.keys() - self.exception_handlers
        self.exception_handlers = parent_handlers.copy()
        self.exception_handlers.update(local_handlers)
        for key in removed:
            self.exception_handlers.pop(key, None)
        self.inherited_handlers = parent_handlers.copy()

    def build_middleware_stack(self) -> ASGIApp:
        self.sync_configuration()
        self.sync_documentation()
        self.exception_handlers[ParentFallbackError] = relay_fallback_error
        original_handlers: ExceptionHandlers = {
            error: self.exception_handlers[error]
            for error in VALIDATION_ERRORS
            if error in self.exception_handlers
        }
        self.exception_handlers.update(
            validation_handlers(self.exception_handlers)
        )
        try:
            stack = super().build_middleware_stack()
        finally:
            del self.exception_handlers[ParentFallbackError]
            for error in VALIDATION_ERRORS:
                if error in original_handlers:
                    self.exception_handlers[error] = original_handlers[error]
                else:
                    self.exception_handlers.pop(error, None)
        root = self.parent_app.middleware_stack
        # Leave inherited server errors to the parent after its user middleware.
        if (
            isinstance(root, ServerErrorMiddleware)
            and isinstance(stack, ServerErrorMiddleware)
            and stack.handler is root.handler
            and stack.debug == root.debug
        ):
            return stack.app
        return (
            preserve_fallback_errors(stack)
            if isinstance(stack, ServerErrorMiddleware)
            else stack
        )


@asynccontextmanager
async def mounted_lifespan(
    mounted: list[BaseRoute], _: FastAPI
) -> AsyncIterator[None]:
    async with AsyncExitStack() as stack:
        for route in mounted:
            if isinstance(route, Mount) and isinstance(
                versioned := route.app, VersionedFastAPI
            ):
                versioned.sync_configuration()
                versioned.sync_documentation()
                await stack.enter_async_context(versioned.mounted_lifespan())
        yield
