"""Bind static async streams to their module owner."""

from collections.abc import AsyncGenerator, AsyncIterable, Callable
from types import MethodType
from typing import cast

from ..invocation import stream_dependencies
from .worker import STREAM_WRAPPER

__all__ = ["ClassStreamAction", "StaticStreamAction", "is_original_stream"]


def is_original_stream(value: object) -> bool:
    function = getattr(value, "__func__", value)
    return callable(function) and function is getattr(
        function, STREAM_WRAPPER, None
    )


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


class ClassStreamAction(StaticStreamAction[..., object]):
    def __get__(
        self, instance: object | None, owner: type[object]
    ) -> Callable[..., AsyncGenerator[object, None]]:
        wrapped = stream_dependencies(
            MethodType(self.__wrapped__, owner), owner=instance
        )
        vars(wrapped).update(
            (key, value)
            for key, value in vars(self).items()
            if key != "__wrapped__"
        )
        vars(wrapped)["binding_owner"] = instance
        return wrapped
