"""Track cached values that depend on an invocation resource."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

__all__ = [
    "read_cached",
    "resource_resolution",
    "resource_use",
    "resource_used",
    "uses_resource",
]


class ResourceUse:
    used = False


resource_use: ContextVar[ResourceUse | None] = ContextVar(
    "fastsprout_resource_use", default=None
)


def resource_used() -> None:
    if (use := resource_use.get()) is not None:
        use.used = True


def uses_resource[V](cache: dict[object, V], key: object) -> bool:
    return cache.get((resource_use, key)) is True


def read_cached[V](cache: dict[object, V], key: object) -> V:
    if uses_resource(cache, key):
        resource_used()
    return cache[key]


@contextmanager
def resource_resolution[V](
    cache: dict[object, V | bool], key: object, *, cache_value: bool = True
) -> Iterator[None]:
    use = ResourceUse()
    token = resource_use.set(use)
    try:
        yield
    finally:
        resource_use.reset(token)
        if use.used:
            resource_used()
    if cache_value and use.used:
        cache[(resource_use, key)] = True
    elif cache_value:
        cache.pop((resource_use, key), None)
