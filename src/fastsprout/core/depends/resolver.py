from collections.abc import AsyncGenerator, Awaitable, Callable, Generator
from typing import Protocol, runtime_checkable

from fastsprout.core.types.schema import Schema

__all__ = ["DependencyResolvable", "SchemaProvider"]

type SchemaProvider = Callable[
    ...,
    Schema
    | Awaitable[Schema]
    | Generator[Schema, None, object]
    | AsyncGenerator[Schema, None],
]


@runtime_checkable
class DependencyResolvable(Protocol):
    def resolve[T: Schema](
        self,
        annotation: type[T],
        resolve_provider: Callable[[SchemaProvider], Schema],
    ) -> T: ...

    async def aresolve[T: Schema](
        self,
        annotation: type[T],
        resolve_provider: Callable[[SchemaProvider], Awaitable[Schema]],
    ) -> T: ...
