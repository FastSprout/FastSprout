"""Execute dependencies with the arguments of the current invocation."""

from asyncio import CancelledError
from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    AsyncIterator,
    Awaitable,
    Callable,
    Sequence,
)
from contextlib import aclosing, asynccontextmanager, nullcontext
from functools import partial, wraps
from inspect import (
    BoundArguments,
    Signature,
    isasyncgenfunction,
    isgeneratorfunction,
    signature,
    unwrap,
)
from typing import Protocol, runtime_checkable
from uuid import UUID, uuid4

from fastsprout.core.types import Chunk
from fastsprout.core.types.iterable import resolve_any_iterable
from fastsprout.core.types.protocols.ables import ACloseable, Hashable

from .bindings import dependency_bindings, provider_key
from .errors import DependencyTypeError
from .injector import inject_depends
from .marker import DependsClass
from .providers import use_group_provider
from .scope import (
    async_invocation_scope,
    isolate_stream,
    stream_invocation_scope,
)

__all__ = ["DependencyOwnable", "stream_dependencies", "with_dependencies"]


@runtime_checkable
class DependencyOwnable(Protocol):
    @property
    def dependencies(self) -> Sequence[DependsClass]: ...


class InvocationBindings:
    def __init__[**P, R](
        self,
        arguments: BoundArguments,
        function: Callable[P, R],
    ) -> None:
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
        return (
            self.token
            if arguments.arguments
            or (provider_key(provider) in self.providers and not resource)
            else None
        )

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
) -> Callable[P, Awaitable[R]]:
    parameters = signature(function)

    @wraps(function)
    async def call(*args: P.args, **kwargs: P.kwargs) -> R:
        bindings = InvocationBindings(
            parameters.bind_partial(*args, **kwargs), function
        )
        owner = bindings.arguments.arguments.get("self")
        with use_group_provider(owner):
            inherited = (
                owner.dependencies
                if isinstance(owner, DependencyOwnable)
                else ()
            )
            checks = (*inherited, *dependencies)
            bindings.providers = {
                provider_key(inject_depends.provider(dependency, None))
                for dependency in checks
            }
            async with async_invocation_scope():
                with dependency_bindings(bindings):
                    bound = await inject_depends.ainject(function, args, kwargs)
                    bound.apply_defaults()
                    bindings.arguments.arguments.update(bound.arguments)
                    for dependency in checks:
                        result = await inject_depends.aresolve(dependency, None)
                        if isinstance(result, Chunk):
                            bindings.replace_chunk(result, bound)
                    return await function(*bound.args, **bound.kwargs)

    return call


@asynccontextmanager
async def close_stream_iterator[T](
    source: AsyncIterable[T],
) -> AsyncIterator[AsyncIterator[T]]:
    iterator = (
        aiter(source)
        if isinstance(source, AsyncIterable)
        else resolve_any_iterable(source)
    )
    async with (
        aclosing(iterator)
        if isinstance(iterator, AsyncGenerator)
        or isinstance(iterator, ACloseable)
        else nullcontext()
    ):
        yield iterator


async def iterate_stream[**P, T](
    parameters: Signature,
    source: Callable[P, Awaitable[AsyncIterable[T]]],
    *args: P.args,
    **kwargs: P.kwargs,
) -> AsyncGenerator[T, None]:
    owner = parameters.bind_partial(*args, **kwargs).arguments.get("self")
    with use_group_provider(owner):
        async with (
            stream_invocation_scope(),
            close_stream_iterator(await source(*args, **kwargs)) as iterator,
        ):
            step: Callable[[], Awaitable[T]] = iterator.__anext__
            while True:
                try:
                    item = await step()
                except StopAsyncIteration:
                    return
                step = iterator.__anext__
                try:
                    yield item
                except (Exception, BaseExceptionGroup, CancelledError) as error:
                    if not isinstance(iterator, AsyncGenerator):
                        raise
                    step = partial(iterator.athrow, error)


def stream_dependencies[**P, T](
    function: Callable[P, AsyncIterable[T]],
) -> Callable[P, AsyncGenerator[T, None]]:
    @wraps(function)
    async def source(*args: P.args, **kwargs: P.kwargs) -> AsyncIterable[T]:
        return function(*args, **kwargs)

    return isolate_stream(
        wraps(function)(
            partial(
                iterate_stream, signature(function), with_dependencies(source)
            )
        )
    )
