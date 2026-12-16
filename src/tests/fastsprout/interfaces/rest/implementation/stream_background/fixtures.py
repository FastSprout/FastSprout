from collections.abc import AsyncIterator, Callable
from functools import wraps


def trace_stream[**P](
    events: list[str],
    function: Callable[P, AsyncIterator[int]],
) -> Callable[P, AsyncIterator[int]]:
    @wraps(function)
    async def wrapped(*args: P.args, **kwargs: P.kwargs) -> AsyncIterator[int]:
        events.append("decorator")
        async for value in function(*args, **kwargs):
            yield value

    return wrapped


async def tracked(events: list[str], name: str) -> AsyncIterator[int]:
    events.append(f"{name} open")
    try:
        yield 1
    finally:
        events.append(f"{name} close")
