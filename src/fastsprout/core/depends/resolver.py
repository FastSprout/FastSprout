from collections.abc import AsyncGenerator, Awaitable, Callable, Generator
from typing import Protocol, runtime_checkable

from typing_extensions import TypeVar

from fastsprout.core.types.schema import Schema

__all__ = ["DependencyResolvable", "SchemaProvider"]

S = TypeVar("S", bound=Schema, default=Schema, covariant=True)

SchemaProvider = Callable[
    ...,
    S | Awaitable[S] | Generator[S, None, object] | AsyncGenerator[S, None],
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
