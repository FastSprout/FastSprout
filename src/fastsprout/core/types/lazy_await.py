import inspect
from asyncio import Lock
from collections.abc import (
    AsyncGenerator,
    Awaitable,
    Callable,
)
from typing import overload

from typing_extensions import TypeIs

from ..exceptions import FastSproutAttributeError
from .iterable import stream_source
from .protocols.ables import AsyncIterableResolvable, AwaitGenerator

__all__ = ["LazyAwait"]


def is_awaitable[R](value: Awaitable[R] | R) -> TypeIs[Awaitable[R]]:
    return isinstance(value, Awaitable)


class LazyAwait[R](Awaitable[R]):
    __slots__ = ("factory", "resolution_lock", "result")

    @overload
    def __init__(self, factory: Callable[[], Awaitable[R]]) -> None: ...

    @overload
    def __init__(self, factory: Callable[[], R]) -> None: ...

    @overload
    def __init__(self, factory: Callable[[], Awaitable[R] | R]) -> None: ...

    def __init__(self, factory: Callable[[], Awaitable[R] | R]) -> None:
        self.factory: Callable[[], Awaitable[R] | R] = factory
        self.result: tuple[R] | None = None
        self.resolution_lock: Lock = Lock()

    async def resolve(self) -> R:
        async with self.resolution_lock:
            if self.result is None:
                pending = self.factory()
                self.result = (
                    await pending if is_awaitable(pending) else pending,
                )
            return self.result[0]

    def __getattr__(self, name: str) -> Callable[..., "LazyAwait[object]"]:
        if name.startswith("__") and name.endswith("__"):
            raise FastSproutAttributeError(name)

        def call(*args: object, **kwargs: object) -> LazyAwait[object]:
            async def step() -> object:
                target = await self.resolve()
                result = getattr(target, name)(*args, **kwargs)
                if isinstance(result, LazyAwait) or inspect.isawaitable(result):
                    return await result
                return result

            return LazyAwait(step)

        return call

    def __await__(self) -> AwaitGenerator[R]:
        return self.resolve().__await__()

    async def __aiter__[T](
        self: AsyncIterableResolvable[T],
    ) -> AsyncGenerator[T, None]:
        async with stream_source(await self.resolve()) as iterator:
            async for item in iterator:
                yield item

    def __repr__(self) -> str:
        state = "pending" if self.result is None else repr(self.result[0])
        return f"<LazyAwait {state}>"
