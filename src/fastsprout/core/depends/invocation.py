"""Execute dependencies with the arguments of the current invocation."""

from asyncio import CancelledError
from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    Awaitable,
    Callable,
    Sequence,
)
from functools import partial, wraps
from inspect import Signature, isasyncgenfunction, signature
from typing import TypeGuard

from fastsprout.core.types import Chunk

from .bindings import dependency_bindings, provider_key
from .fields import (
    NativeFieldValue,
    action_field_resources,
    copy_owner_fields,
    field_retention,
    field_scope,
    field_value,
    field_values,
    prepare_thread_fields,
    retain_field_resources,
    set_field_value,
    stream_result_scope,
)
from .injector import inject_depends
from .invocation_bindings import InvocationBindings, inherit_field_bindings
from .marker import DependsClass
from .protocols import DependencyFieldsOwnable, DependencyOwnable
from .providers import use_group_provider
from .resource_tracking import (
    stream_errors,
    track_resource_use,
    validate_stream_result,
)
from .scope import async_invocation_scope, stream_invocation_scope
from .signature import LazySignature
from .stream import prepare_stream_source
from .stream.worker import (
    STREAM_SOURCE,
    STREAM_WRAPPER,
    StreamEnd,
    close_stream_iterator,
    isolate_stream,
    stream_children,
)
from .sync_invocation import sync_dependencies, sync_generator_dependencies

__all__ = [
    "DependencyOwnable",
    "SyncFunctionAction",
    "is_dependency_stream",
    "is_sync_action",
    "stream_dependencies",
    "sync_dependencies",
    "sync_generator_dependencies",
    "with_dependencies",
]

STREAM_MARKER = "__fastsprout_dependency_stream__"
SYNC_ACTION_MARKER = "__fastsprout_sync_action__"


def is_dependency_stream(
    value: object,
) -> TypeGuard[Callable[..., AsyncGenerator[object, None]]]:
    return isasyncgenfunction(value) and bool(
        getattr(value, STREAM_MARKER, False)
    )


def is_sync_action(value: object) -> TypeGuard[Callable[..., object]]:
    return callable(value) and bool(getattr(value, SYNC_ACTION_MARKER, False))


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


async def resolve_fields(
    owner: object,
    fields: Sequence[tuple[object, DependsClass, object]],
) -> None:
    for field, marker, annotation in fields:
        values = field_values.get()
        value = None if values is None else values.get((id(owner), id(field)))
        if isinstance(value, NativeFieldValue) and value.depth > 1:
            await value.get(use_cache=marker.use_cache)
        if not field_value(owner, field)[0]:
            value = await inject_depends.aresolve(marker, annotation)
            set_field_value(owner, field, value)


def with_dependencies[**P, R](
    function: Callable[P, Awaitable[R]],
    dependencies: Sequence[DependsClass] = (),
    *,
    method: bool = False,
    bound_owner: object | None = None,
    skip_fields: bool = False,
    managed_result: bool = False,
) -> Callable[P, Awaitable[R]]:
    get_signature = LazySignature(function)

    @wraps(function)
    async def call(*args: P.args, **kwargs: P.kwargs) -> R:
        sig = get_signature()
        name = next(iter(sig.parameters), "self") if method else "self"
        ctx = InvocationBindings(sig.bind_partial(*args, **kwargs), function)
        owner = (
            bound_owner
            if bound_owner is not None
            else ctx.arguments.arguments.get(name)
        )
        ctx.receiver = (
            owner if method or bound_owner is not None else ctx.receiver
        )
        with (
            stream_errors() as errors,
            use_group_provider(owner),
            field_retention(owner) as deferred,
        ):
            inherited = (
                owner.dependencies
                if isinstance(owner, DependencyOwnable)
                else ()
            )
            checks = (*inherited, *dependencies)
            fields = (
                owner.__fastsprout_field_dependencies__
                if not skip_fields
                and isinstance(owner, DependencyFieldsOwnable)
                else ()
            )
            inherit_field_bindings(ctx, fields)
            ctx.field_providers = {
                provider_key(inject_depends.provider(marker, annotation))
                for _, marker, annotation in fields
            }
            ctx.providers = {
                provider_key(inject_depends.provider(dependency, None))
                for dependency in checks
            } | ctx.field_providers
            with field_scope(None if skip_fields else owner, retain=deferred):
                async with (
                    async_invocation_scope(),
                    action_field_resources(
                        bool(fields) and bound_owner is None
                    ) as resources,
                ):
                    with dependency_bindings(ctx):
                        with track_resource_use() as use:
                            bound = await inject_depends.ainject(
                                function, args, kwargs
                            )
                            bound.apply_defaults()
                            ctx.arguments.arguments.update(bound.arguments)
                            for dependency in checks:
                                result = await inject_depends.aresolve(
                                    dependency, None
                                )
                                if isinstance(result, Chunk):
                                    ctx.replace_chunk(result, bound)
                            await resolve_fields(owner, fields)
                        if bound_owner is not None:
                            prepare_thread_fields(
                                owner, (field for field, _, _ in fields)
                            )
                        with stream_result_scope(function) as managed:
                            result = await function(*bound.args, **bound.kwargs)
                        validate_stream_result(
                            result,
                            errors,
                            used=use.used,
                            managed=deferred
                            or skip_fields
                            or managed
                            or managed_result,
                        )
                        retain_field_resources(
                            resources, result, deferred=deferred
                        )
                        return result

    return call


async def iterate_stream[**P, T](
    parameters: Signature,
    source: Callable[P, Awaitable[AsyncIterable[T]]],
    bound_owner: object | None,
    receiver_name: str,
    *args: P.args,
    **kwargs: P.kwargs,
) -> AsyncGenerator[T | StreamEnd, None]:
    owner = (
        bound_owner
        if bound_owner is not None
        else parameters.bind_partial(*args, **kwargs).arguments.get(
            receiver_name
        )
    )
    fields = (
        owner.__fastsprout_field_dependencies__
        if isinstance(owner, DependencyFieldsOwnable)
        else ()
    )
    ctx = InvocationBindings(parameters.bind_partial(*args, **kwargs), source)
    ctx.receiver = owner
    with use_group_provider(owner), field_retention(owner) as deferred:
        inherit_field_bindings(ctx, fields)
        parent = field_values.get() if deferred else None
        with field_scope(owner) as values, dependency_bindings(ctx):
            ctx.field_providers = {
                provider_key(inject_depends.provider(marker, annotation))
                for _, marker, annotation in fields
            }
            async with stream_invocation_scope(), stream_children():
                await resolve_fields(owner, fields)
                copy_owner_fields(owner, values, parent)
                async with close_stream_iterator(
                    await source(*args, **kwargs)
                ) as iterator:
                    step: Callable[[], Awaitable[T]] = iterator.__anext__
                    while True:
                        try:
                            item = await step()
                        except StopAsyncIteration:
                            break
                        step = iterator.__anext__
                        try:
                            yield item
                        except (
                            Exception,
                            BaseExceptionGroup,
                            CancelledError,
                        ) as error:
                            if not isinstance(iterator, AsyncGenerator):
                                raise
                            step = partial(iterator.athrow, error)
                    yield StreamEnd()


def stream_dependencies[**P, T](
    function: Callable[P, AsyncIterable[T]],
    *,
    owner: object | None = None,
    receiver: bool | None = None,
) -> Callable[P, AsyncGenerator[T, None]]:
    parameters = signature(function)

    @wraps(function)
    async def source(*args: P.args, **kwargs: P.kwargs) -> AsyncIterable[T]:
        return function(*args, **kwargs)

    already_injected = is_dependency_stream(function) and prepare_stream_source(
        function, source, getattr(function, STREAM_WRAPPER, None)
    )
    wrapped = isolate_stream(
        wraps(function)(
            partial(
                iterate_stream,
                parameters,
                source
                if already_injected
                else with_dependencies(source, skip_fields=True),
                owner,
                next(iter(parameters.parameters), "") if receiver else "self",
            )
        )
    )
    vars(wrapped)[STREAM_MARKER] = True
    vars(wrapped)[STREAM_SOURCE] = function
    vars(wrapped)[STREAM_WRAPPER] = wrapped
    return wrapped
