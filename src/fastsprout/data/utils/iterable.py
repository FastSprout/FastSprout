from collections.abc import AsyncGenerator, AsyncIterator

from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types import AnyIterable
from fastsprout.core.types.iterable import resolve_any_iterable, stream_source

__all__ = [
    "achain",
    "check_chunk_size",
    "chunked",
    "resolve_any_iterable",
]


class InvalidChunkSizeError(FastSproutError, ValueError):
    """A stream or batch requires a positive chunk size."""


def check_chunk_size(size: int) -> None:
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        raise InvalidChunkSizeError("chunk_size must be positive integer")


async def chunked[T](
    values: AnyIterable[T], size: int
) -> AsyncIterator[list[T]]:
    check_chunk_size(size)
    buffer: list[T] = []
    async with stream_source(resolve_any_iterable(values)) as source:
        async for item in source:
            buffer.append(item)
            if len(buffer) == size:
                yield buffer
                buffer = []
    if buffer:
        yield buffer


async def achain[T](*its: AnyIterable[T]) -> AsyncGenerator[T, None]:
    for it in its:
        async with stream_source(resolve_any_iterable(it)) as source:
            async for item in source:
                yield item
