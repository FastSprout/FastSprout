from collections.abc import AsyncIterator
from contextlib import aclosing

from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.types import AnyIterable
from fastsprout.core.types.iterable import resolve_any_iterable

__all__ = ["achain", "check_chunk_size", "chunked", "resolve_any_iterable"]


class InvalidChunkSizeError(FastSproutError, ValueError):
    """A stream or batch requires a positive chunk size."""


def check_chunk_size(size: int) -> None:
    if size <= 0:
        raise InvalidChunkSizeError("chunk_size must be positive")


async def chunked[T](
    values: AnyIterable[T], size: int
) -> AsyncIterator[list[T]]:
    check_chunk_size(size)
    buffer: list[T] = []
    async with aclosing(resolve_any_iterable(values)) as source:
        async for item in source:
            buffer.append(item)
            if len(buffer) == size:
                yield buffer
                buffer = []
    if buffer:
        yield buffer


async def achain[T](*its: AnyIterable[T]) -> AsyncIterator[T]:
    for it in its:
        async for item in resolve_any_iterable(it):
            yield item
