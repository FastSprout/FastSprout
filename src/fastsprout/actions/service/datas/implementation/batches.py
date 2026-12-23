"""Execute CRUD dependencies and backend writes on bounded input chunks."""

from collections.abc import (
    AsyncGenerator,
    AsyncIterator,
    Awaitable,
    Callable,
    Sequence,
)
from functools import wraps
from operator import add
from typing import Annotated, Concatenate, Protocol

from annotated_types import Ge

from fastsprout.core.depends.invocation import (
    DependencyOwnable,
    with_dependencies,
)
from fastsprout.core.depends.providers import (
    has_group_provider,
    use_group_provider,
)
from fastsprout.core.depends.scope import async_invocation_scope, isolate_stream
from fastsprout.core.types import AnyIterable, Chunk, LazyAwait
from fastsprout.core.types.iterable import stream_source
from fastsprout.data.entity import Entitieable
from fastsprout.data.streams.implementation.base_common_stream import (
    BaseCommonStream,
)
from fastsprout.data.streams.protocols import AsyncCommonStreamable
from fastsprout.data.types import Valuable
from fastsprout.data.utils.iterable import check_chunk_size, chunked

__all__ = ["batch_count", "batch_stream"]


class BatchOwnable(DependencyOwnable, Protocol):
    chunk_size: Annotated[int, Ge(1)]


def batches[Owner: BatchOwnable, Input, Result, **P](
    function: Callable[
        Concatenate[Owner, AnyIterable[Input], P], Awaitable[Result]
    ],
) -> Callable[
    Concatenate[Owner, AnyIterable[Input], P], AsyncGenerator[Result, None]
]:
    run = with_dependencies(function)

    @wraps(function)
    def call(
        owner: Owner,
        values: AnyIterable[Input],
        /,
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> AsyncGenerator[Result, None]:
        size = owner.chunk_size
        check_chunk_size(size)

        async def iterate() -> AsyncGenerator[Result, None]:
            with use_group_provider(owner):
                async with (
                    async_invocation_scope(),
                    stream_source(chunked(values, size)) as chunks,
                ):
                    async for chunk in chunks:
                        yield await run(
                            owner,
                            Chunk(chunk),
                            *args,
                            **kwargs,
                        )

        return open_batch_stream(owner, iterate)

    return call


async def open_batch_stream[T](
    owner: BatchOwnable, iterate: Callable[[], AsyncGenerator[T, None]]
) -> AsyncGenerator[T, None]:
    stream = isolate_stream(iterate) if has_group_provider(owner) else iterate
    async with stream_source(stream()) as results:
        async for result in results:
            yield result


async def flatten_batches[T](
    chunks: AsyncGenerator[Sequence[T], None],
) -> AsyncIterator[T]:
    async with stream_source(chunks):
        async for results in chunks:
            for result in results:
                yield result


def batch_stream[
    Owner: BatchOwnable,
    Input,
    Result: Valuable | Entitieable,
    **P,
](
    function: Callable[
        Concatenate[Owner, AnyIterable[Input], P], Awaitable[Sequence[Result]]
    ],
) -> Callable[
    Concatenate[Owner, AnyIterable[Input], P], AsyncCommonStreamable[Result]
]:
    run = batches(function)

    @wraps(function)
    def call(
        owner: Owner,
        values: AnyIterable[Input],
        /,
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> BaseCommonStream[Result]:
        return BaseCommonStream(
            flatten_batches(run(owner, values, *args, **kwargs))
        )

    return call


def batch_count[Owner: BatchOwnable, Input, **P](
    function: Callable[
        Concatenate[Owner, AnyIterable[Input], P], Awaitable[int]
    ],
) -> Callable[Concatenate[Owner, AnyIterable[Input], P], LazyAwait[int]]:
    run = batches(function)

    @wraps(function)
    def call(
        owner: Owner,
        values: AnyIterable[Input],
        /,
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> LazyAwait[int]:
        return BaseCommonStream(run(owner, values, *args, **kwargs)).reduce(
            add, 0
        )

    return call
