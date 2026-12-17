"""Apply application OpenAPI customizations to each version's schema."""

from collections.abc import Awaitable, Callable
from copy import copy, deepcopy
from threading import local
from typing import Never, cast

from fastapi import FastAPI, Request, Response
from fastapi.routing import APIRouter
from starlette.types import ASGIApp

__all__ = [
    "COPIED_OPENAPI_METADATA",
    "LIVE_DOCS_METADATA",
    "OPENAPI_METADATA",
    "ExceptionHandlers",
    "RootFastAPI",
    "copy_openapi_metadata",
    "refresh_openapi_metadata",
    "snapshot_openapi_metadata",
    "versioned_openapi",
]

type ExceptionHandlers = dict[
    int | type[Exception],
    Callable[[Request, Never], Response | Awaitable[Response]],
]

OPENAPI_METADATA = (
    "title",
    "summary",
    "description",
    "terms_of_service",
    "contact",
    "license_info",
    "openapi_tags",
    "openapi_external_docs",
    "separate_input_output_schemas",
    "openapi_version",
    "webhooks",
)
COPIED_OPENAPI_METADATA = (
    "contact",
    "license_info",
    "openapi_external_docs",
    "openapi_tags",
    "servers",
    "webhooks",
)
SWAGGER_MAPPINGS = ("swagger_ui_init_oauth", "swagger_ui_parameters")
LIVE_DOCS_METADATA = frozenset(
    {
        *SWAGGER_MAPPINGS,
        "openapi_url",
        "root_path_in_servers",
        "title",
        "swagger_ui_oauth2_redirect_url",
    }
)
OPENAPI_ATTRIBUTES = LIVE_DOCS_METADATA.union(
    OPENAPI_METADATA,
    (
        "docs_url",
        "extra",
        "openapi_schema",
        "redoc_url",
        "router",
        "servers",
        "state",
        "version",
    ),
)

# OpenAPI callbacks are synchronous; spawned tasks must not retain their scope.
version_context: local = local()
type SwaggerCopies = dict[str, tuple[object, object]]
type OpenAPIScope = tuple[FastAPI, FastAPI, SwaggerCopies]


def swagger_copies() -> SwaggerCopies:
    return cast(OpenAPIScope, version_context.selected)[2]


def swagger_value(child: FastAPI, name: str) -> object:
    value = getattr(child, name)
    if name in vars(child) or not isinstance(value, dict):
        return value
    copies = swagger_copies()
    if name not in copies:
        copies[name] = (value, deepcopy(value))
    return copies[name][1]


def copy_openapi_metadata(value: object) -> object:
    if isinstance(value, APIRouter):
        router = copy(value)
        router.routes = value.routes.copy()
        return router
    return deepcopy(value)


def openapi_metadata_state(value: object) -> object:
    return (
        tuple(map(id, value.routes)) if isinstance(value, APIRouter) else value
    )


def snapshot_openapi_metadata(value: object) -> tuple[object, object]:
    return value, deepcopy(openapi_metadata_state(value))


def refresh_openapi_metadata(
    local_value: object, parent_value: object, previous: tuple[object, object]
) -> bool:
    source, state = previous
    local_state = openapi_metadata_state(local_value)
    return local_state == state and (
        parent_value is not source
        or openapi_metadata_state(parent_value) != state
    )


class RootFastAPI(FastAPI):
    def build_middleware_stack(self) -> ASGIApp:
        self.mounted_exception_handlers: ExceptionHandlers = (
            self.exception_handlers.copy()
        )
        return super().build_middleware_stack()

    def __getattribute__(self, name: str) -> object:
        if name in OPENAPI_ATTRIBUTES:
            selected = object.__getattribute__(self, "selected_version")()
            if selected is not None:
                if name in SWAGGER_MAPPINGS:
                    return swagger_value(selected, name)
                return getattr(selected, name)
        return super().__getattribute__(name)

    def __setattr__(self, name: str, value: object) -> None:
        if name in OPENAPI_ATTRIBUTES:
            selected = self.selected_version()
            if selected is not None:
                setattr(selected, name, value)
                swagger_copies().pop(name, None)
                return
        super().__setattr__(name, value)

    def __delattr__(self, name: str) -> None:
        if (name in LIVE_DOCS_METADATA or name in {"extra", "state"}) and (
            selected := self.selected_version()
        ) is not None:
            delattr(selected, name)
            swagger_copies().pop(name, None)
            return
        super().__delattr__(name)

    def selected_version(self) -> FastAPI | None:
        selected = cast(
            OpenAPIScope | None,
            getattr(version_context, "selected", None),
        )
        return selected[1] if selected and selected[0] is self else None

    def openapi(self) -> dict[str, object]:
        selected = self.selected_version()
        return FastAPI.openapi(selected if selected is not None else self)


def versioned_openapi(parent: FastAPI, child: FastAPI) -> dict[str, object]:
    previous = getattr(version_context, "selected", None)
    copies: SwaggerCopies = {}
    version_context.selected = (parent, child, copies)
    try:
        return parent.openapi()
    finally:
        version_context.selected = previous
        for name, (source, local_value) in copies.items():
            if name not in vars(child) and local_value != source:
                setattr(child, name, local_value)
