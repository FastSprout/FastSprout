from asyncio import CancelledError
from collections.abc import (
    AsyncGenerator,
    AsyncIterable,
    AsyncIterator,
    Generator,
    Iterator,
)
from collections.abc import Iterable as RuntimeIterable
from contextlib import (
    aclosing,
    asynccontextmanager,
    closing,
    nullcontext,
)
from functools import partial

from fastsprout.core.exceptions import FastSproutError

from .protocols.ables import ACloseable, AIterable, Iterable

__all__ = [
    "AnyIterable",
    "Chunk",
    "resolve_any_iterable",
    "stream_source",
]

type AnyIterable[S] = Iterable[S] | AIterable[S]


@asynccontextmanager
async def stream_source[T](
    iterable: AsyncIterable[T],
) -> AsyncIterator[AsyncGenerator[T, None]]:
    source = (
        iterable
        if isinstance(iterable, AsyncGenerator)
        else resolve_async_iterable(iterable)
    )
    async with aclosing(source):
        try:
            yield source
        except (Exception, BaseExceptionGroup, CancelledError) as error:
            try:
                await source.athrow(error)
            except StopAsyncIteration:
                pass
            raise


def resolve_any_iterable[S](
    iterable: AnyIterable[S],
) -> AsyncGenerator[S, None]:
    if isinstance(iterable, AsyncIterable):
        return resolve_async_iterable(iterable)
    return resolve_sync_iterable(iterable)


async def resolve_async_iterable[S](
    iterable: AsyncIterable[S],
) -> AsyncGenerator[S, None]:
    iterator = aiter(iterable)
    async with (
        aclosing(iterator)
        if isinstance(iterator, ACloseable)
        else nullcontext(iterator)
    ):
        next_item = partial(anext, iterator)
        step = next_item
        while True:
            try:
                item = await step()
            except StopAsyncIteration:
                return
            step = next_item
            try:
                yield item
            except (Exception, BaseExceptionGroup, CancelledError) as error:
                if not isinstance(iterator, AsyncGenerator):
                    raise
                step = partial(iterator.athrow, error)


class IterableTypeError(FastSproutError, TypeError):
    """The source cannot be iterated."""


def sync_iterator[S](iterable: AnyIterable[S]) -> Iterator[S]:
    if not isinstance(iterable, RuntimeIterable):
        raise IterableTypeError("Expected an iterable or async iterable")
    return iter(iterable)


async def resolve_sync_iterable[S](
    iterable: AnyIterable[S],
) -> AsyncGenerator[S, None]:
    iterator = sync_iterator(iterable)
    with (
        closing(iterator)
        if isinstance(iterator, Generator)
        else nullcontext(iterator)
    ):
        next_item = partial(next, iterator)
        step = next_item
        while True:
            try:
                item = step()
            except StopIteration:
                return
            step = next_item
            try:
                yield item
            except (Exception, BaseExceptionGroup, CancelledError) as error:
                if not isinstance(iterator, Generator):
                    raise
                step = partial(iterator.throw, error)


class Chunk[T](AsyncIterable[T]):
    """A lazy input batch that dependencies may replace."""

    def __init__(self, source: AnyIterable[T]) -> None:
        self.source: AnyIterable[T] = source

    def __aiter__(self) -> AsyncIterator[T]:
        return resolve_any_iterable(self.source)
