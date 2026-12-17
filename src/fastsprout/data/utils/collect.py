import inspect
from collections.abc import AsyncIterator, Callable, Coroutine, Sequence
from functools import wraps

from fastsprout.data.exceptions import NotFoundError

__all__ = ["collect", "collect_first", "collect_one"]


def collect[T, **P](
    func: Callable[P, AsyncIterator[T]],
) -> Callable[P, Coroutine[object, object, Sequence[T]]]:
    """Convert an async-generator yielding ``Sequence[T]`` chunks
    into a regular async function returning a flat ``list[T]``."""

    @wraps(func)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> list[T]:
        return [x async for x in func(*args, **kwargs)]

    vars(wrapper)["__signature__"] = inspect.signature(func)
    return wrapper


def collect_first[T, **P](
    func: Callable[P, AsyncIterator[Sequence[T]]],
) -> Callable[P, Coroutine[object, object, T | None]]:
    """Return the first item from the async-generator, or ``None``."""

    @wraps(func)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T | None:
        kwargs.setdefault("chunk_size", 1)
        async for chunk in func(*args, **kwargs):
            for item in chunk:
                return item
        return None

    vars(wrapper)["__signature__"] = inspect.signature(func)
    return wrapper


def collect_one[T, **P](
    func: Callable[P, AsyncIterator[Sequence[T]]],
) -> Callable[P, Coroutine[object, object, T]]:
    """Return the first item from the async-generator or raise
    ``NotFoundError`` if there are none."""

    @wraps(func)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        kwargs.setdefault("chunk_size", 1)
        async for chunk in func(*args, **kwargs):
            for item in chunk:
                return item
        raise NotFoundError()

    vars(wrapper)["__signature__"] = inspect.signature(func)
    return wrapper
