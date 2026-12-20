"""Share native request dependencies with service actions."""

from collections.abc import AsyncIterator

from fastapi import Depends
from fastapi.params import Depends as DependsClass

from fastsprout.core.depends.fields import field_scope, set_native_field_value
from fastsprout.core.depends.marker import DependsClass as CoreDependsClass
from fastsprout.core.depends.protocols import DependencyFieldsOwnable
from fastsprout.interfaces.common import BoundAction

from .execution import adapt_request_provider
from .providers import core_safe

__all__ = ["native_group_dependencies"]


def native_field(
    owner: object, field: object, marker: CoreDependsClass, annotation: object
) -> DependsClass | None:
    provider = marker.dependency or annotation
    if not callable(provider) or core_safe(provider, owner):
        return None
    dependency = Depends(
        adapt_request_provider(provider, owner), use_cache=marker.use_cache
    )

    async def capture(value: object = dependency) -> AsyncIterator[None]:
        with field_scope():
            set_native_field_value(owner, field, value)
            yield

    return Depends(capture)


def native_group_dependencies(action: BoundAction) -> tuple[DependsClass, ...]:
    owner = getattr(
        action.action, "__self__", getattr(action.action, "binding_owner", None)
    )
    if not isinstance(owner, DependencyFieldsOwnable):
        return ()
    return tuple(
        dependency
        for field, marker, annotation in owner.__fastsprout_field_dependencies__
        if (dependency := native_field(owner, field, marker, annotation))
        is not None
    )
