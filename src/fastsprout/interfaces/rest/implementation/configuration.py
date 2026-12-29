"""Merge REST declaration metadata and documented responses."""

from __future__ import annotations

from http import HTTPMethod, HTTPStatus
from inspect import Signature, signature
from types import UnionType
from typing import (
    TYPE_CHECKING,
    Annotated,
    Union,
    get_args,
    get_origin,
)

from fastapi import status
from fastapi.datastructures import Default, DefaultPlaceholder
from fastapi.responses import JSONResponse
from fastapi.utils import get_value_or_default, is_body_allowed_for_status_code
from starlette.responses import Response

from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types.aliases import (
    AliasBinding,
    resolve_alias,
    resolve_type_parameter,
    specialize_alias,
)
from fastsprout.interfaces.common import BoundAction

from ..declaration import UNSET, RouteBinding, RouteOptions, Unset
from ..status import HttpStatus
from .handler_docs import (
    handler_errors,
    response_default_status,
    validation_statuses,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from fastapi import FastAPI
    from fastapi.routing import APIRoute

__all__ = [
    "document_native_errors",
    "documented_responses",
    "response_defaults",
    "response_model",
    "route_options",
    "route_signature",
    "status_number",
    "success_status",
]


def route_signature(
    app: FastAPI, method: HTTPMethod, path: str, options: RouteOptions
) -> Signature:
    native = signature(app.router.add_api_route)
    unsupported = options.keys() - native.parameters.keys()
    if unsupported:
        raise FastSproutError(
            f"REST {method} {path}: FastAPI does not support options {', '.join(sorted(unsupported))}"
        )
    return native


def is_response(member: object, generics: list[AliasBinding]) -> bool:
    resolved, bindings, _ = resolve_alias(member)
    resolved = resolve_type_parameter(resolved, [*generics, *bindings])
    resolved, _, _ = resolve_alias(resolved)
    return isinstance(resolved, type) and issubclass(resolved, Response)


def filter_responses(
    member: object, generics: list[AliasBinding], seen: frozenset[int]
) -> tuple[object, bool]:
    if is_response(member, generics):
        return None, True
    value, bindings, metadata = resolve_alias(member)
    value = resolve_type_parameter(value, [*generics, *bindings])
    if id(member) in seen or get_origin(value) not in (Union, UnionType):
        return member, False
    results = [
        filter_responses(item, [*generics, *bindings], seen | {id(member)})
        for item in get_args(value)
    ]
    if not any(changed for _, changed in results):
        return member, False
    data = tuple(item for item, _ in results if item is not None)
    if not data:
        return None, True
    model = specialize_alias(Union[data], bindings)  # noqa: UP007
    return (Annotated[model, *metadata] if metadata else model), True


def response_model(
    handler: Callable[..., object], status_code: int | None
) -> object:
    annotation, generics, metadata = resolve_alias(
        signature(handler).return_annotation
    )
    if is_response(annotation, generics):
        return None
    if get_origin(annotation) not in (Union, UnionType):
        return Default(None)
    members = get_args(annotation)
    results = [
        filter_responses(member, generics, frozenset()) for member in members
    ]
    data = tuple(member for member, _ in results if member is not None)
    if not any(changed for _, changed in results):
        return Default(None)
    if not data or (
        len(data) == 1
        and (
            (
                nullable := resolve_alias(
                    resolve_type_parameter(data[0], generics)
                )[0]
            )
            is None
            or nullable is type(None)
        )
        and not is_body_allowed_for_status_code(status_code)
    ):
        return None
    model = specialize_alias(Union[data], generics)  # noqa: UP007
    return Annotated[model, *metadata] if metadata else model


def route_options(action: BoundAction) -> RouteOptions:
    options: RouteOptions = {}
    for item in (*reversed(action.group_bindings), *reversed(action.bindings)):
        if isinstance(item, RouteBinding):
            inherited = options.get("dependencies")
            declared = item.route_options.get("dependencies")
            options.update(item.route_options)
            if inherited:
                options["dependencies"] = (*inherited, *(declared or ()))
    return options


def status_number(name: HttpStatus | None) -> int | None:
    if name is None:
        return None
    code = (
        getattr(status, name, None)
        if name in get_args(HttpStatus.__value__)
        else None
    )
    if isinstance(code, int):
        return code
    raise FastSproutError(f"Unknown REST HTTP status {name!r}")


def response_defaults(
    action: BoundAction, binding: RouteBinding
) -> tuple[HttpStatus | None, type[Response] | None]:
    groups = (
        [binding]
        + [
            item
            for item in action.bindings
            if isinstance(item, RouteBinding) and item.method is None
        ]
        + [
            item
            for item in action.group_bindings
            if isinstance(item, RouteBinding)
        ]
    )
    code: HttpStatus | Unset | None = next(
        (item.status_code for item in groups if item.status_code is not UNSET),
        None,
    )
    response = next(
        (
            item.response_class
            for item in groups
            if item.response_class is not UNSET
        ),
        None,
    )
    return (
        None if isinstance(code, Unset) else code,
        None if isinstance(response, Unset) else response,
    )


def error_description(code: int) -> str:
    try:
        return HTTPStatus(code).phrase
    except ValueError:
        return "HTTP Error"


def success_status(
    code: int | None,
    response: type[Response] | None,
    app: FastAPI,
) -> int:
    if code is not None or not app.openapi_url:
        return code if code is not None else 200
    selected = get_value_or_default(
        response if response is not None else Default(JSONResponse),
        app.router.default_response_class,
    )
    if isinstance(selected, DefaultPlaceholder):
        selected = selected.value
    default = response_default_status(selected)
    return default if default is not None else 200


def documented_responses(
    inherited: dict[int | str, dict[str, object]],
    errors: set[int],
    custom: dict[int | str, dict[str, object]],
    success: int,
) -> dict[int | str, dict[str, object]]:
    documented: dict[int | str, dict[str, object]] = {
        code: inherited.get(
            code,
            inherited.get(
                str(code),
                custom.get(
                    matching_response_key(custom, f"{code // 100}XX"),
                    inherited.get(
                        matching_response_key(inherited, f"{code // 100}XX"),
                        custom.get(
                            matching_response_key(custom, "default"),
                            inherited.get(
                                matching_response_key(inherited, "default"),
                                {"description": error_description(code)},
                            ),
                        ),
                    ),
                ),
            ),
        )
        for code in errors | {status.HTTP_500_INTERNAL_SERVER_ERROR}
        if code != success and code not in custom and str(code) not in custom
    }
    return {**documented, **custom}


def matching_response_key[V](responses: dict[int | str, V], key: str) -> str:
    normalized = key.upper()
    return next(
        (
            candidate
            for candidate in reversed(responses)
            if isinstance(candidate, str) and candidate.upper() == normalized
        ),
        key,
    )


def native_errors(route: APIRoute, app: FastAPI) -> set[int]:
    errors = validation_statuses(route, app)
    pending = list(route.dependant.dependencies)
    while pending:
        dependency = pending.pop()
        pending.extend(dependency.dependencies)
        errors.update(handler_errors(dependency.call, app))
    return errors


def document_native_errors(route: APIRoute, success: int, app: FastAPI) -> None:
    for code in native_errors(route, app):
        if (
            code == success
            or code in route.responses
            or str(code) in route.responses
        ):
            continue
        wildcard = matching_response_key(route.responses, f"{code // 100}XX")
        source = (
            wildcard
            if wildcard in route.responses
            else matching_response_key(route.responses, "default")
        )
        route.responses[code] = route.responses.get(
            source, {"description": error_description(code)}
        )
        if source in route.response_fields:
            route.response_fields[code] = route.response_fields[source]
