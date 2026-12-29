"""Mount REST actions by module name and major version."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import (
    AsyncIterator,
    Awaitable,
    Callable,
    Iterable,
)
from functools import partial
from http import HTTPMethod
from inspect import isasyncgenfunction as is_stream
from inspect import signature
from re import fullmatch, sub

from fastapi import Depends, FastAPI
from fastapi.datastructures import Default
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.routing import APIRoute
from packaging.utils import canonicalize_name
from pydantic.alias_generators import to_snake
from starlette.routing import BaseRoute, Route

from fastsprout.core.exceptions import FastSproutError
from fastsprout.interfaces.common import (
    BoundAction,
)

from ...common.implementation.datas.actions import CRUD_ACTION
from ..declaration import RouteOptions
from .configuration import (
    document_native_errors,
    documented_responses,
    response_model,
    route_signature,
    success_status,
)
from .deferred_core import deferred_endpoint
from .execution import crud_endpoint
from .handler_docs import handler_errors
from .nested_security import adapt_route_dependency
from .path_validation import native_registration, prepare_route
from .query_overrides import scoped_core_overrides
from .refresh_docs import document_after_startup
from .request_scope import preserve_parent_root_path
from .responses import attachment_schema, response_endpoint
from .routes import RouteSpec, route_for
from .stream import stream_endpoint, stream_resources
from .versioned import VersionedFastAPI, VersionedRouter

__all__ = ["mount_actions"]

type RouteEntry = tuple[BoundAction, RouteSpec]


def register_websocket(
    app: FastAPI, route: RouteSpec, endpoint: Callable[..., Awaitable[object]]
) -> None:
    options = route.options or {}
    with native_registration("WebSocket", route.path):
        app.add_api_websocket_route(
            route.path,
            endpoint,
            name=options.get("name"),
            dependencies=options.get("dependencies"),
        )


def last_api_route(app: FastAPI, previous: int) -> APIRoute:
    if len(app.routes) <= previous or not isinstance(
        route := app.routes[-1], APIRoute
    ):
        raise FastSproutError("REST registration did not create an API route")
    prepare_route(route)
    return route


def register_route(
    app: FastAPI,
    registered: set[tuple[str, str]],
    method: HTTPMethod,
    path: str,
    pattern: str,
    handler: Callable[..., Awaitable[object] | AsyncIterator[object]],
    *,
    status_code: int | None,
    response_class: type[Response] | None,
    errors: Callable[[], set[int]],
    options: RouteOptions,
) -> None:
    if (key := (method, pattern)) in registered:
        raise FastSproutError(f"Duplicate REST route {method} {path}")
    registered.add(key)
    route_options = options.copy()
    native_signature = route_signature(app, method, path, route_options)
    if is_stream(handler):
        dependencies = options.get("dependencies") or ()
        route_options["dependencies"] = [
            Depends(stream_resources),
            *dependencies,
        ]
    custom_responses = route_options.pop("responses", None) or {}
    if signature(handler).return_annotation is FileResponse:
        response_class = FileResponse
        custom_responses = {
            status_code or 200: attachment_schema(),
            **custom_responses,
        }
    primary = success_status(status_code, response_class, app)
    route_options["responses"] = documented_responses(
        app.router.responses, errors(), custom_responses, primary
    )
    response = (
        response_class if response_class is not None else Default(JSONResponse)
    )
    previous = len(app.routes)
    model = response_model(handler, status_code)
    try:
        arguments = native_signature.bind(
            path,
            handler,
            methods=[method],
            status_code=status_code,
            response_class=response,
            response_model=model,
            **route_options,
        )
    except TypeError as error:
        raise FastSproutError(f"REST {method} {path}: {error}") from error
    with native_registration(method, path):
        app.router.add_api_route(*arguments.args, **arguments.kwargs)
    route = last_api_route(app, previous)
    document_native_errors(route, primary, app)
    document_after_startup(app, route, errors, custom_responses, primary)


def validate_openapi_operations(app: FastAPI) -> None:
    documented: set[tuple[str, str]] = set()
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.include_in_schema:
            continue
        template = sub(r"\{[^}]+\}", "{}", route.path_format)
        for method in route.methods or ():
            key = (method, template)
            if key in documented:
                raise FastSproutError(
                    f"Duplicate REST OpenAPI operation {method} {route.path_format}"
                )
            documented.add(key)


def adapt_route_options(route: RouteSpec, owner: object) -> RouteSpec:
    options = (route.options or {}).copy()
    dependencies = options.get("dependencies")
    if not dependencies:
        return route
    options["dependencies"] = [
        adapt_route_dependency(dependency, owner) for dependency in dependencies
    ]
    return route._replace(options=options)


def versioned_app(
    major: int, routes: list[RouteEntry], parent: FastAPI
) -> FastAPI:
    app = VersionedFastAPI(
        # The parent owns telemetry, including when it explicitly disables it.
        telemetry={"tracing": False, "metrics": False, "logs": False},
        debug=parent.debug,
        title=parent.title,
        summary=parent.summary,
        description=parent.description,
        terms_of_service=parent.terms_of_service,
        contact=parent.contact,
        license_info=parent.license_info,
        openapi_tags=parent.openapi_tags,
        openapi_external_docs=parent.openapi_external_docs,
        separate_input_output_schemas=parent.separate_input_output_schemas,
        servers=parent.servers,
        openapi_url=parent.openapi_url,
        docs_url=parent.docs_url,
        redoc_url=parent.redoc_url,
        swagger_ui_oauth2_redirect_url=parent.swagger_ui_oauth2_redirect_url,
        swagger_ui_init_oauth=parent.swagger_ui_init_oauth,
        swagger_ui_parameters=parent.swagger_ui_parameters,
        version=str(major),
        webhooks=parent.webhooks,
    )
    app.openapi_version = parent.openapi_version
    app.inherit_handlers(parent)
    app.router = VersionedRouter(app, parent)
    registered = {
        (method, route.path_regex.pattern)
        for route in app.routes
        if isinstance(route, Route)
        for method in route.methods or ()
    }
    for action, route in sorted(
        routes, key=lambda entry: entry[1].path_priority
    ):
        call = deferred_endpoint(action.action, route.contract)
        owner = getattr(
            action.action,
            "__self__",
            getattr(action.action, "binding_owner", None),
        )
        route = adapt_route_options(route, owner)
        with scoped_core_overrides(
            app.router,
            call,
            (route.options or {}).get("dependencies") or (),
            owner,
        ):
            if route.method is None:
                key = ("WEBSOCKET", route.pattern)
                if key in registered:
                    raise FastSproutError(
                        f"Duplicate WebSocket route {route.path}"
                    )
                registered.add(key)
                previous = len(app.routes)
                register_websocket(app, route, call)
                if len(app.routes) <= previous:
                    raise FastSproutError(
                        "REST registration did not create an API route"
                    )
                prepare_route(app.routes[-1])
                continue
            register_route(
                app,
                registered,
                route.method,
                route.path,
                route.pattern,
                stream_endpoint(call, route.contract.stream_item, action.action)
                if route.contract.stream_item is not None
                else response_endpoint(
                    crud_endpoint(call)
                    if CRUD_ACTION in action.bindings
                    else call,
                    action.action,
                    route.status_code,
                ),
                status_code=route.status_code,
                response_class=route.response_class,
                errors=partial(handler_errors, action.action, app),
                options=route.options or {},
            )
    validate_openapi_operations(app)
    return app


def module_mount(
    action: BoundAction,
    prefix: str,
    owners: dict[tuple[str, int], Callable[[], int | None]],
) -> tuple[str, int]:
    get = action.read_module_major
    major = get() if get is not None else None
    if get is None or major is None:
        raise FastSproutError(
            f"Missing module version for REST action {action.name}; "
            "install the module package or set project.version in pyproject.toml"
        )
    name = canonicalize_name(to_snake(action.module_name)).strip("-")
    if not fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        raise FastSproutError(
            f"Invalid REST module name {action.module_name!r}"
        )
    key = (name, major)
    if owners.setdefault(key, get) is not get:
        raise FastSproutError(
            f"Duplicate REST module mount {prefix}/{name}/v{major}"
        )
    return key


def mount_actions(
    app: FastAPI,
    actions: Iterable[BoundAction],
    prefix: str,
    mounted: list[BaseRoute],
) -> None:
    versions: dict[tuple[str, int], list[RouteEntry]] = defaultdict(list)
    owners: dict[tuple[str, int], Callable[[], int | None]] = {}
    for action in actions:
        if (route := route_for(action, app.router.prefix)) is None:
            continue
        key = module_mount(action, prefix, owners)
        versions[key].append((action, route))
    for (name, major), routes in versions.items():
        app.mount(
            f"{prefix}/{name}/v{major}", versioned_app(major, routes, app)
        )
        mount = app.routes[-1]
        preserve_parent_root_path(mount)
        mounted.append(mount)
