"""Bind static async streams to their module owner."""

from collections.abc import AsyncGenerator, AsyncIterable, Callable
from typing import cast

from .invocation import stream_dependencies

__all__ = ["StaticStreamAction"]


class StaticStreamAction[**P, T]:
    def __init__(self, function: Callable[P, AsyncIterable[T]]) -> None:
        self.__wrapped__ = function

    def __get__(
        self, instance: object | None, owner: type[object]
    ) -> Callable[P, AsyncGenerator[T, None]]:
        if getattr(self.__wrapped__, "binding_owner", None) is not None:
            return cast(Callable[P, AsyncGenerator[T, None]], self.__wrapped__)
        wrapped = stream_dependencies(self.__wrapped__, owner=instance)
        vars(wrapped)["binding_owner"] = instance
        return wrapped
