"""Resolve action group fields in synchronous calls."""

from collections.abc import Callable, Generator, Sequence
from contextvars import copy_context
from functools import wraps
from inspect import signature

from .bindings import current_bindings, dependency_bindings, provider_key
from .fields import field_scope, field_value, set_field_value
from .injector import inject_depends
from .invocation_bindings import InvocationBindings
from .marker import DependsClass, Middleware
from .method import has_invocation_receiver
from .protocols import DependencyBindable, DependencyFieldsOwnable
from .providers import current_provider, use_group_provider
from .scope import invocation_scope
from .stream.sync import SyncInvocationStream

__all__ = [
    "SyncFunctionAction",
    "observe_result",
    "sync_dependencies",
    "sync_generator_dependencies",
]

SYNC_ACTION_MARKER = "__fastsprout_sync_action__"


class SyncFunctionAction[**P, R]:
    __fastsprout_sync_action__ = True

    def __init__(self, function: Callable[P, R]) -> None:
        self.__wrapped__ = function

    def __call__(self, *args: P.args, **kwargs: P.kwargs) -> R:
        return self.__wrapped__(*args, **kwargs)

    def __get__(
        self, instance: object | None, owner: type[object]
    ) -> Callable[P, R]:
        if instance is None:
            return self

        @wraps(self.__wrapped__)
        def bound(*args: P.args, **kwargs: P.kwargs) -> R:
            with use_group_provider(instance):
                return self.__wrapped__(*args, **kwargs)

        vars(bound)["binding_owner"] = instance
        return bound


def observe_result(
    result: object,
    fields: Sequence[tuple[object, DependsClass, object]],
    checks: Sequence[DependsClass] = (),
) -> None:
    for _, marker, _ in reversed(fields):
        if isinstance(marker, Middleware):
            marker.on_result(result)
    for check in reversed(checks):
        if isinstance(check, Middleware):
            check.on_result(result)


def resolve_sync_fields(owner: object) -> None:
    if not isinstance(owner, DependencyFieldsOwnable):
        return
    for field, marker, annotation in owner.__fastsprout_field_dependencies__:
        if not field_value(owner, field)[0]:
            value = inject_depends.resolve(marker, annotation)
            set_field_value(owner, field, value)


def sync_bindings[**P, R](
    function: Callable[P, R],
    args: tuple[object, ...],
    kwargs: dict[str, object],
    owner: object,
    parent: DependencyBindable | None,
) -> DependencyBindable | None:
    if not isinstance(owner, DependencyFieldsOwnable):
        return parent
    if not owner.__fastsprout_field_dependencies__:
        return parent
    bindings = InvocationBindings(
        signature(function).bind_partial(*args, **kwargs),
        function,
        parent,
    )
    bindings.receiver = owner
    return bindings


def bind_field_providers(
    bindings: DependencyBindable | None, owner: object
) -> None:
    if isinstance(bindings, InvocationBindings) and isinstance(
        owner, DependencyFieldsOwnable
    ):
        bindings.field_providers = {
            provider_key(inject_depends.provider(marker, annotation))
            for _, marker, annotation in owner.__fastsprout_field_dependencies__
        }


def sync_dependencies[**P, R](
    function: Callable[P, R], *, receiver: bool | None = None
) -> Callable[P, R]:
    if getattr(function, SYNC_ACTION_MARKER, False):
        return function
    name = next(iter(signature(function).parameters), "")
    injected = inject_depends(function)

    @wraps(function)
    def call(*args: P.args, **kwargs: P.kwargs) -> R:
        method = has_invocation_receiver(call, name, receiver)
        owner = None
        if method:
            owner = args[0] if args else kwargs.get(name)
        with use_group_provider(owner):
            bindings = sync_bindings(
                function, args, kwargs, owner, current_bindings()
            )
            with (
                dependency_bindings(bindings, owner, method),
                invocation_scope(),
                field_scope(owner),
            ):
                bind_field_providers(bindings, owner)
                resolve_sync_fields(owner)
                result = injected(*args, **kwargs)
                if isinstance(owner, DependencyFieldsOwnable):
                    observe_result(
                        result, owner.__fastsprout_field_dependencies__
                    )
                return result

    vars(call)[SYNC_ACTION_MARKER] = True
    return call


def sync_generator_dependencies[**P, T, S, R](
    function: Callable[P, Generator[T, S, R]],
    *,
    receiver: bool | None = None,
) -> Callable[P, Generator[T, S, R]]:
    name = next(iter(signature(function).parameters), "")
    injected = inject_depends(function)

    @wraps(function)
    def call(*args: P.args, **kwargs: P.kwargs) -> Generator[T, S, R]:
        method = has_invocation_receiver(call, name, receiver)
        owner = (
            args[0] if method and args else kwargs.get(name) if method else None
        )
        with use_group_provider(owner):
            if (
                not isinstance(owner, DependencyFieldsOwnable)
                or not owner.__fastsprout_field_dependencies__
            ):
                with dependency_bindings(current_bindings(), owner, method):
                    source = injected(*args, **kwargs)
                return SyncInvocationStream(
                    source, copy_context(), current_provider.get()
                ).iterate()
            context, provider, parent = (
                copy_context(),
                current_provider.get(),
                current_bindings(),
            )

        def scoped() -> Generator[T, S, R]:
            bindings = sync_bindings(function, args, kwargs, owner, parent)
            with (
                dependency_bindings(bindings, owner, method),
                invocation_scope(),
                field_scope(owner),
            ):
                bind_field_providers(bindings, owner)
                resolve_sync_fields(owner)
                result = yield from injected(*args, **kwargs)
                observe_result(result, owner.__fastsprout_field_dependencies__)
                return result

        return SyncInvocationStream(scoped(), context, provider).iterate()

    vars(call)[SYNC_ACTION_MARKER] = True
    return call
