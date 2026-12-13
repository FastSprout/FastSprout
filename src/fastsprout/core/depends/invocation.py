"""Execute dependencies with the arguments of the current invocation."""

from asyncio import CancelledError
from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    Awaitable,
    Callable,
    Generator,
    Sequence,
)
from contextvars import copy_context
from functools import partial, wraps
from inspect import (
    BoundArguments,
    Signature,
    isasyncgenfunction,
    isgeneratorfunction,
    signature,
    unwrap,
)
from typing import TypeGuard
from uuid import UUID, uuid4

from fastsprout.core.types import Chunk
from fastsprout.core.types.protocols.ables import Hashable

from .bindings import current_bindings, dependency_bindings, provider_key
from .errors import DependencyTypeError
from .injector import inject_depends
from .marker import DependsClass
from .protocols import DependencyOwnable
from .providers import current_provider, use_group_provider, uses_receiver
from .scope import async_invocation_scope, stream_invocation_scope
from .stream import prepare_stream_source
from .stream.sync import SyncInvocationStream
from .stream.worker import (
    STREAM_SOURCE,
    STREAM_WRAPPER,
    StreamEnd,
    close_stream_iterator,
    isolate_stream,
    stream_children,
)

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


def sync_dependencies[**P, R](
    function: Callable[P, R], *, receiver: bool | None = None
) -> Callable[P, R]:
    if getattr(function, SYNC_ACTION_MARKER, False):
        return function
    if receiver is None:
        receiver = next(iter(signature(function).parameters), None) == "self"
    injected = inject_depends(function)

    @wraps(function)
    def call(*args: P.args, **kwargs: P.kwargs) -> R:
        owner = args[0] if receiver and args else None
        if receiver and not args and kwargs:
            owner = kwargs.get(next(iter(signature(function).parameters), ""))
        with (
            use_group_provider(owner),
            dependency_bindings(current_bindings(), owner, receiver),
        ):
            return injected(*args, **kwargs)

    vars(call)[SYNC_ACTION_MARKER] = True
    return call


def sync_generator_dependencies[**P, T, S, R](
    function: Callable[P, Generator[T, S, R]],
    *,
    receiver: bool | None = None,
) -> Callable[P, Generator[T, S, R]]:
    if receiver is None:
        receiver = next(iter(signature(function).parameters), None) == "self"
    injected = inject_depends(function)

    @wraps(function)
    def call(*args: P.args, **kwargs: P.kwargs) -> Generator[T, S, R]:
        owner = args[0] if receiver and args else None
        if receiver and not args and kwargs:
            owner = kwargs.get(next(iter(signature(function).parameters), ""))
        with use_group_provider(owner):
            with dependency_bindings(current_bindings(), owner, receiver):
                source = injected(*args, **kwargs)
            provider = current_provider.get()
            context = copy_context()
        return SyncInvocationStream(source, context, provider).iterate()

    vars(call)[SYNC_ACTION_MARKER] = True
    return call


class InvocationBindings:
    def __init__[**P, R](
        self, arguments: BoundArguments, function: Callable[P, R]
    ) -> None:
        self.receiver = getattr(function, "__self__", None)
        self.token: UUID = uuid4()
        self.providers: set[Hashable] = set()
        self.cache_keys: set[Hashable] = set()
        self.arguments: BoundArguments = arguments
        self.arguments.apply_defaults()
        operation = getattr(unwrap(function), "__name__", None)
        if not isinstance(operation, str):
            operation = type(function).__name__
        self.arguments.arguments.setdefault("operation", operation)

    def bind(self, arguments: BoundArguments) -> None:
        inject_depends.bind(arguments, self.arguments)

    def key[**P, R](
        self, signature: Signature, provider: Callable[P, R]
    ) -> UUID | None:
        arguments = signature.bind_partial()
        self.bind(arguments)
        resource = isasyncgenfunction(provider) or isgeneratorfunction(provider)
        if arguments.arguments or uses_receiver(provider):
            return self.token
        cached = provider_key(provider) in self.providers and not resource
        return self.token if cached else None

    def replace_chunk[T](
        self, replacement: Chunk[T], bound: BoundArguments
    ) -> None:
        names = [
            name
            for name, value in bound.arguments.items()
            if isinstance(value, Chunk)
        ]
        if len(names) != 1:
            raise DependencyTypeError(
                "A Chunk result requires exactly one Chunk argument"
            )
        name = names[0]
        bound.arguments[name] = replacement
        self.arguments.arguments[name] = replacement
        self.token = uuid4()


def with_dependencies[**P, R](
    function: Callable[P, Awaitable[R]],
    dependencies: Sequence[DependsClass] = (),
    *,
    method: bool = False,
) -> Callable[P, Awaitable[R]]:
    sig = signature(function)
    name = next(iter(sig.parameters), "self") if method else "self"

    @wraps(function)
    async def call(*args: P.args, **kwargs: P.kwargs) -> R:
        ctx = InvocationBindings(sig.bind_partial(*args, **kwargs), function)
        owner = ctx.arguments.arguments.get(name)
        ctx.receiver = owner if method else ctx.receiver
        with use_group_provider(owner):
            inherited = (
                owner.dependencies
                if isinstance(owner, DependencyOwnable)
                else ()
            )
            checks = (*inherited, *dependencies)
            ctx.providers = {
                provider_key(inject_depends.provider(dependency, None))
                for dependency in checks
            }
            async with async_invocation_scope():
                with dependency_bindings(ctx):
                    bound = await inject_depends.ainject(function, args, kwargs)
                    bound.apply_defaults()
                    ctx.arguments.arguments.update(bound.arguments)
                    for dependency in checks:
                        result = await inject_depends.aresolve(dependency, None)
                        if isinstance(result, Chunk):
                            ctx.replace_chunk(result, bound)
                    return await function(*bound.args, **bound.kwargs)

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
    with use_group_provider(owner):
        async with (
            stream_invocation_scope(),
            stream_children(),
            close_stream_iterator(await source(*args, **kwargs)) as iterator,
        ):
            step: Callable[[], Awaitable[T]] = iterator.__anext__
            while True:
                try:
                    item = await step()
                except StopAsyncIteration:
                    break
                step = iterator.__anext__
                try:
                    yield item
                except (Exception, BaseExceptionGroup, CancelledError) as error:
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
                source if already_injected else with_dependencies(source),
                owner,
                next(iter(parameters.parameters), "") if receiver else "self",
            )
        )
    )
    vars(wrapped)[STREAM_MARKER] = True
    vars(wrapped)[STREAM_SOURCE] = function
    vars(wrapped)[STREAM_WRAPPER] = wrapped
    return wrapped
