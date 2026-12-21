"""Resolve security added to a Core dependency after route registration."""

from collections.abc import Awaitable, Callable
from dataclasses import replace
from functools import partial, wraps
from inspect import Parameter, signature
from typing import NamedTuple, get_type_hints

from fastapi.params import Depends

from fastsprout.core.depends.fields import is_managed_stream
from fastsprout.core.depends.invocation import with_dependencies
from fastsprout.core.depends.marker import FastSproutDepends, dependency_marker
from fastsprout.core.depends.providers import use_group_provider
from fastsprout.interfaces.common.implementation.contract import (
    ActionContract,
    publish_signature,
)

from .core_security import CoreSecurityDependency, tag_core
from .execution import invoke_action
from .providers import (
    effective_provider,
    native_security,
    replace_dependency,
)
from .routes import endpoint

__all__ = ["DEFERRED_CORE_ATTRIBUTE", "DeferredCore", "deferred_endpoint"]

DEFERRED_CORE_ATTRIBUTE = "__fastsprout_deferred_core__"
UNSET = object()


class DeferredCore(NamedTuple):
    hidden: str
    name: str
    provider: Callable[..., object]
    tag: CoreSecurityDependency


async def unresolved() -> object:
    return UNSET


def configured_parameter(
    parameter: Parameter,
    annotation: object,
    owner: object,
) -> CoreSecurityDependency | None:
    marker, annotation = dependency_marker(parameter, annotation)
    if not isinstance(marker, FastSproutDepends):
        return None
    provider = marker.dependency or annotation
    if not callable(provider):
        return None
    target = effective_provider(marker, annotation, owner)
    if native_security(provider) or native_security(
        target, resolve=partial(effective_provider, owner=owner)
    ):
        return None
    return CoreSecurityDependency(
        provider,
        owner,
        marker,
        annotation,
        target,
        True,
        root=True,
        deferred=True,
    )


def expose_existing(
    contract: ActionContract, name: str, tag: CoreSecurityDependency
) -> ActionContract | None:
    existing = contract.signature.parameters.get(name)
    if existing is None:
        return None
    marker, _ = dependency_marker(existing, existing.annotation)
    if not isinstance(marker, Depends) or not callable(marker.dependency):
        return None
    tagged = tag_core(marker.dependency, replace(tag, exposed=True))
    updated = replace_dependency(
        existing, marker, replace(marker, dependency=tagged)
    )
    parameters = [
        updated if item.name == name else item
        for item in contract.signature.parameters.values()
    ]
    return contract._replace(
        signature=contract.signature.replace(parameters=parameters)
    )


async def positional_action(
    native: Callable[..., object], owner: object, values: dict[str, object]
) -> object:
    original = signature(native)

    @wraps(native)
    async def bridge(**resolved: object) -> object:
        bound = original.bind_partial()
        bound.arguments.update(resolved)
        return await invoke_action(native, list(bound.args), bound.kwargs)

    publish_signature(
        bridge,
        original.replace(
            parameters=[
                parameter.replace(kind=Parameter.KEYWORD_ONLY)
                for parameter in original.parameters.values()
            ]
        ),
    )
    with use_group_provider(owner):
        return await with_dependencies(
            bridge, managed_result=is_managed_stream(native)
        )(**values)


def hidden_name(index: int, names: set[str]) -> str:
    result = f"__fastsprout_dependency_{index}"
    while result in names:
        result += "_"
    names.add(result)
    return result


def deferred_parameters(
    native: Callable[..., object], contract: ActionContract, owner: object
) -> tuple[ActionContract, list[DeferredCore]]:
    original = signature(native)
    try:
        hints = get_type_hints(native, include_extras=True)
    except (TypeError, ValueError, NameError):
        hints = {}
    additions: list[DeferredCore] = []
    names = set(original.parameters)
    for index, parameter in enumerate(original.parameters.values()):
        annotation = hints.get(parameter.name, parameter.annotation)
        tag = configured_parameter(parameter, annotation, owner)
        if tag is None:
            continue
        exposed = expose_existing(contract, parameter.name, tag)
        if exposed is not None:
            contract = exposed
            continue
        additions.append(
            DeferredCore(
                hidden_name(index, names),
                parameter.name,
                tag_core(unresolved, tag),
                tag,
            )
        )
    return contract, additions


def deferred_endpoint(
    native: Callable[..., object], contract: ActionContract
) -> Callable[..., Awaitable[object]]:
    owner = getattr(native, "__self__", getattr(native, "binding_owner", None))
    contract, additions = deferred_parameters(native, contract, owner)
    call = action_endpoint(native, contract, owner)
    if not additions:
        return call
    return deferred_dispatch(native, call, owner, additions)


def action_endpoint(
    native: Callable[..., object], contract: ActionContract, owner: object
) -> Callable[..., Awaitable[object]]:
    original = signature(native)
    exposed = [
        parameter
        for parameter in contract.signature.parameters.values()
        if parameter.kind == Parameter.POSITIONAL_ONLY
    ]
    native_positional = [
        parameter.name
        for parameter in original.parameters.values()
        if parameter.kind == Parameter.POSITIONAL_ONLY
    ]
    if [parameter.name for parameter in exposed] == native_positional[
        : len(exposed)
    ]:
        return endpoint(native, contract)
    if not all(
        isinstance(
            dependency_marker(parameter, parameter.annotation)[0], Depends
        )
        for parameter in exposed
    ):
        return endpoint(native, contract)

    async def adapted(*args: object, **kwargs: object) -> object:
        values = contract.signature.bind_partial(*args, **kwargs).arguments
        return await positional_action(native, owner, dict(values))

    publish_signature(adapted, contract.signature)
    return endpoint(adapted, contract)


def deferred_dispatch(
    native: Callable[..., object],
    call: Callable[..., Awaitable[object]],
    owner: object,
    additions: list[DeferredCore],
) -> Callable[..., Awaitable[object]]:
    original = signature(native)

    @wraps(call)
    async def dispatch(**values: object) -> object:
        positional = False
        for item in additions:
            value = values.pop(item.hidden, UNSET)
            if value is not UNSET:
                values[item.name] = value
                positional |= (
                    original.parameters[item.name].kind
                    == Parameter.POSITIONAL_ONLY
                )
        if positional:
            return await positional_action(native, owner, values)
        return await call(**values)

    vars(dispatch)[DEFERRED_CORE_ATTRIBUTE] = additions
    return dispatch
