"""Translate native actions and their REST metadata into FastAPI routes."""

from collections.abc import Awaitable, Callable, Container
from functools import partial
from http import HTTPMethod
from inspect import Parameter, signature
from re import findall, sub
from typing import NamedTuple

from fastapi._compat import field_annotation_is_scalar
from fastapi.params import Body, Depends, Param, ParamTypes, Path
from starlette.convertors import FloatConvertor, PathConvertor, StringConvertor
from starlette.responses import Response
from starlette.routing import compile_path

from fastsprout.core.depends.marker import FastSproutDepends, dependency_marker
from fastsprout.core.exceptions import FastSproutError
from fastsprout.interfaces.common import BoundAction, Operation
from fastsprout.interfaces.common.groups import includes
from fastsprout.interfaces.common.implementation.callable import (
    original_function,
)
from fastsprout.interfaces.common.implementation.contract import (
    ActionContract,
    action_contract,
    publish_signature,
)

from ...common.datas import selected_action
from ...common.implementation.datas.actions import CRUD_ACTION
from ..crud_routes import crud_route
from ..declaration import RouteBinding, RouteOptions, rest
from ..rules import valid_rest_stack
from .configuration import response_defaults, route_options, status_number
from .execution import invoke_action, prepare_route_parameter
from .group_dependencies import native_group_dependencies
from .path_validation import (
    infrastructure_parameter,
    parameter_parts,
    query_alias,
)
from .providers import ProviderKey, shared_dependency

__all__ = ["RouteSpec", "endpoint", "path_name", "route_for"]


class RouteSpec(NamedTuple):
    method: HTTPMethod | None
    path: str
    contract: ActionContract
    pattern: str
    path_priority: tuple[bool, int, int, int]
    status_code: int | None = None
    response_class: type[Response] | None = None
    options: RouteOptions | None = None


def endpoint(
    native: Callable[..., object],
    contract: ActionContract,
) -> Callable[..., Awaitable[object]]:
    parameters = contract.signature.parameters.values()
    for parameter in parameters:
        if parameter.kind in (Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD):
            raise FastSproutError(
                f"REST action {contract.name} cannot take {parameter.kind} input"
            )
    positional = [
        parameter.name
        for parameter in parameters
        if parameter.kind == Parameter.POSITIONAL_ONLY
    ]
    native_positional = [
        parameter.name
        for parameter in signature(native).parameters.values()
        if parameter.kind == Parameter.POSITIONAL_ONLY
    ]
    if positional != native_positional[: len(positional)]:
        raise FastSproutError(
            f"REST action {contract.name} cannot expose a positional-only input after a dependency"
        )

    async def dispatch(**values: object) -> object:
        args = [values.pop(name) for name in positional]
        return await invoke_action(native, args, values)

    dispatch.__name__ = contract.name
    dispatch.__doc__ = contract.description
    source = original_function(native) or dispatch
    dispatch.__module__ = source.__module__
    dispatch.__qualname__ = source.__qualname__
    publish_signature(
        dispatch,
        contract.signature.replace(return_annotation=None)
        if contract.signature.return_annotation is type(None)
        else contract.signature,
    )
    return dispatch


METHODS = {
    Operation.QUERY: HTTPMethod.GET,
    Operation.CREATE: HTTPMethod.POST,
    Operation.REPLACE: HTTPMethod.PUT,
    Operation.PATCH: HTTPMethod.PATCH,
    Operation.DELETE: HTTPMethod.DELETE,
    Operation.COMMAND: HTTPMethod.POST,
}


def request_marker(parameter: Parameter) -> object:
    _, metadata = parameter_parts(parameter)
    return next(
        (
            item
            for item in reversed(metadata)
            if isinstance(item, Param | Body | Depends)
        ),
        parameter.default,
    )


def path_name(parameter: Parameter) -> str:
    path = request_marker(parameter)
    return (
        path.alias if isinstance(path, Path) and path.alias else parameter.name
    )


def default_path(
    action: BoundAction,
    contract: ActionContract,
    prefix_parameters: Container[str],
) -> str:
    segments = list(contract.hierarchy)
    key = contract.key
    if key is not None and infrastructure_parameter(key):
        key = next(
            (
                parameter
                for parameter in contract.signature.parameters.values()
                if parameter is not contract.key
                and not infrastructure_parameter(parameter)
                and dependency_marker(parameter, parameter.annotation)[0]
                is None
            ),
            None,
        )
    if (
        key is not None
        and (key.default is key.empty or isinstance(key.default, Path))
        and key.annotation is not key.empty
        and field_annotation_is_scalar(parameter_parts(key)[0])
        and not explicit_non_path(key)
        and path_name(key) not in prefix_parameters
    ):
        segments.insert(
            min(len(action.groups) or 1, len(segments)),
            "{" + path_name(key) + "}",
        )
    return "/" + "/".join(segments)


def explicit_non_path(parameter: Parameter) -> bool:
    marker = request_marker(parameter)
    return isinstance(marker, Body | Depends) or (
        isinstance(marker, Param) and marker.in_ != ParamTypes.path
    )


def route_binding(action: BoundAction) -> RouteBinding | None:
    own = [item for item in action.bindings if isinstance(item, RouteBinding)]
    modes = [
        "websocket"
        if item.is_websocket
        else item.method.value.lower()
        if item.method is not None
        else "query"
        for item in own
        if item.is_websocket
        or item.method is not None
        or item.kind is Operation.QUERY
    ]
    if not valid_rest_stack(modes):
        raise FastSproutError(
            f"Incompatible REST decorators for {action.name}: {', '.join(modes)}"
        )
    explicit = {item.method: item for item in own if item.method is not None}
    if explicit:
        return next(iter(explicit.values()))
    for item in (*own, *action.group_bindings):
        if isinstance(item, RouteBinding):
            return item
    return RouteBinding() if includes(action, "rest", rest) else None


def route_for(action: BoundAction, prefix: str) -> RouteSpec | None:
    binding = route_binding(action)
    if binding is None or selected_action(action, "rest", rest) is False:
        return None
    if CRUD_ACTION in action.bindings:
        binding = crud_route(action)
        action = action._replace(bindings=(binding, CRUD_ACTION))
    return build_route(action, prefix, binding)


def build_route(
    action: BoundAction, prefix: str, binding: RouteBinding
) -> RouteSpec:
    cache: dict[ProviderKey, Callable[..., object]] = {}
    core_cache: dict[ProviderKey, Callable[..., object]] = {}
    contract = action_contract(
        action,
        prepare=partial(
            prepare_route_parameter,
            cache=cache,
            core_cache=core_cache,
            owner=getattr(
                action.action,
                "__self__",
                getattr(action.action, "binding_owner", None),
            ),
            path_names=findall(
                r"\{(\w+)(?=[:}])", prefix + (binding.path or "")
            ),
        ),
        metadata_kind="rest",
        expose=lambda marker: (
            isinstance(marker, Depends)
            and not isinstance(marker, FastSproutDepends)
        ),
    )
    contract = contract._replace(
        signature=contract.signature.replace(
            parameters=[
                shared_dependency(parameter, cache)
                for parameter in contract.signature.parameters.values()
            ]
        )
    )
    path = binding.path
    if path is not None and not path.startswith("/"):
        raise FastSproutError(f"REST route must start with '/': {path!r}")
    try:
        path = prefix + (
            path
            if path is not None
            else default_path(
                action, contract, compile_path(prefix)[2] if prefix else ()
            )
        )
        regex, _, params = compile_path(path)
    except (AssertionError, ValueError) as error:
        raise FastSproutError(
            f"Invalid REST route {path if path is not None else prefix!r}: {error}"
        ) from error
    request_signature = contract.signature.replace(
        parameters=[
            query_alias(param, request_marker(param))
            if param.name not in params
            else param
            for param in contract.signature.parameters.values()
        ]
    )
    contract = contract._replace(
        signature=request_signature,
        key=request_signature.parameters[contract.key.name]
        if contract.key is not None
        else None,
    )
    options = route_options(action)
    native_dependencies = native_group_dependencies(action)
    if native_dependencies:
        options["dependencies"] = (
            *native_dependencies,
            *(options.get("dependencies") or ()),
        )
    code, response_class = response_defaults(action, binding)
    return RouteSpec(
        None
        if binding.is_websocket
        else binding.method or METHODS[contract.operation],
        path,
        contract,
        sub(r"\(\?P<[^>]+>", "(?:", regex.pattern),
        (
            any(isinstance(item, PathConvertor) for item in params.values()),
            len(params),
            sum(type(item) is StringConvertor for item in params.values()),
            sum(type(item) is FloatConvertor for item in params.values()),
        ),
        status_code=status_number(code),
        response_class=response_class,
        options=options,
    )
