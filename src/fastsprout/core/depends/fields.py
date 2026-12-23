"""Keep resolved service dependency fields within their invocation."""

from asyncio import current_task
from collections.abc import (
    AsyncIterable,
    AsyncIterator,
    Awaitable,
    Callable,
    Iterator,
)
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from inspect import getattr_static

from .protocols import DependencyFieldsOwnable
from .scope import InvocationResources, dependency_resources

__all__ = [
    "NativeFieldValue",
    "action_field_resources",
    "copy_owner_fields",
    "defer_field_owner",
    "field_retention",
    "field_scope",
    "field_value",
    "field_values",
    "is_managed_stream",
    "managed_stream",
    "prepare_thread_fields",
    "retain_field_resources",
    "set_field_value",
    "set_native_field_value",
    "stream_result_scope",
]

type FieldKey = tuple[int, int]


class FieldValues(dict[FieldKey, object]):
    retained: bool = False


field_values: ContextVar[dict[FieldKey, object] | None] = ContextVar(
    "fastsprout_dependency_fields", default=None
)
deferred_field_owner: ContextVar[DependencyFieldsOwnable | None] = ContextVar(
    "fastsprout_deferred_field_owner", default=None
)
managed_stream_target: ContextVar[list[object] | None] = ContextVar(
    "fastsprout_managed_stream_target", default=None
)


@contextmanager
def managed_stream(native: object) -> Iterator[None]:
    target = [getattr_static(native, "target", native), current_task()]
    token = managed_stream_target.set(target)
    try:
        yield
    finally:
        target.clear()
        managed_stream_target.reset(token)


def is_managed_stream(native: object) -> bool:
    target = managed_stream_target.get()
    return (
        target is not None
        and len(target) == 2
        and target[0] is getattr_static(native, "target", native)
        and target[1] is current_task()
    )


@contextmanager
def stream_result_scope(function: object) -> Iterator[bool]:
    if not is_managed_stream(function):
        yield False
        return
    token = managed_stream_target.set(None)
    try:
        yield True
    finally:
        managed_stream_target.reset(token)


@contextmanager
def defer_field_owner(native: object) -> Iterator[None]:
    owner = getattr(native, "__self__", getattr(native, "binding_owner", None))
    token = deferred_field_owner.set(
        owner if isinstance(owner, DependencyFieldsOwnable) else None
    )
    try:
        yield
    finally:
        deferred_field_owner.reset(token)


@contextmanager
def field_retention(owner: object | None) -> Iterator[bool]:
    if owner is None or owner is not deferred_field_owner.get():
        yield False
        return
    token = deferred_field_owner.set(None)
    try:
        yield True
    finally:
        deferred_field_owner.reset(token)


@asynccontextmanager
async def action_field_resources(
    enabled: bool,
) -> AsyncIterator[InvocationResources | None]:
    parent = dependency_resources.get()
    if (
        not enabled
        or not isinstance(parent, InvocationResources)
        or parent.owner is not current_task()
    ):
        yield None
        return
    resources = InvocationResources(parent)
    token = dependency_resources.set(resources)
    try:
        async with resources:
            yield resources
    finally:
        resources.closed = True
        dependency_resources.reset(token)


def retain_field_resources(
    resources: InvocationResources | None, result: object, *, deferred: bool
) -> None:
    if (
        resources is not None
        and resources.parent is not None
        and (deferred or isinstance(result, (AsyncIterable, Iterator)))
    ):
        values = field_values.get()
        if not deferred and isinstance(values, FieldValues):
            values.retained = True
            resources.parent.callback(values.clear)
        # shortcut: cleanup follows the outer action, until iterators own it.
        resources.parent.push_async_exit(resources.pop_all())


class NativeFieldValue:
    def __init__(
        self,
        value: object,
        resolve: Callable[[bool], Awaitable[object]] | None = None,
        provider: object = None,
        depth: int = 0,
    ) -> None:
        self.value: object = value
        self.resolve = resolve
        self.provider = provider
        self.depth = depth
        self.resolved: bool = False

    def child(self) -> "NativeFieldValue":
        return (
            NativeFieldValue(
                self.value, self.resolve, self.provider, self.depth + 1
            )
            if self.resolve is not None
            else self
        )

    async def get(self, *, use_cache: bool, update: bool = True) -> object:
        if self.resolve is not None and (not self.resolved or not use_cache):
            result = await self.resolve(use_cache)
            if update or not self.resolved:
                self.value = result
                self.resolved = True
            return result
        return self.value


class ThreadFieldValue(NativeFieldValue):
    pass


def clear_owner_fields(values: dict[FieldKey, object], owner: object) -> None:
    for key, value in list(values.items()):
        if key[0] == id(owner):
            if isinstance(value, ThreadFieldValue):
                values[key] = value.value
            elif isinstance(value, NativeFieldValue):
                values[key] = value.child()
            else:
                del values[key]


def copy_owner_fields(
    owner: object | None,
    values: dict[FieldKey, object],
    parent: dict[FieldKey, object] | None,
) -> None:
    if parent is not None and owner is not None:
        parent.update(
            (key, value) for key, value in values.items() if key[0] == id(owner)
        )


@contextmanager
def field_scope(
    owner: object | None = None, *, retain: bool = False
) -> Iterator[dict[FieldKey, object]]:
    parent = field_values.get()
    values = (
        parent if retain and parent is not None else FieldValues(parent or {})
    )
    if owner is not None:
        clear_owner_fields(values, owner)
    token = field_values.set(values)
    try:
        yield values
    finally:
        field_values.reset(token)
        if (
            isinstance(values, FieldValues)
            and values is not parent
            and not values.retained
        ):
            values.clear()


def field_value(owner: object, field: object) -> tuple[bool, object]:
    values = field_values.get()
    key = (id(owner), id(field))
    if values is not None and key in values:
        value = values[key]
        return True, value.value if isinstance(
            value, NativeFieldValue
        ) else value
    return False, None


def set_field_value(owner: object, field: object, value: object) -> None:
    values = field_values.get()
    if values is not None:
        values[(id(owner), id(field))] = value


def set_native_field_value(
    owner: object,
    field: object,
    value: object,
    resolve: Callable[[bool], Awaitable[object]] | None = None,
    provider: object = None,
) -> None:
    set_field_value(owner, field, NativeFieldValue(value, resolve, provider))


def prepare_thread_fields(owner: object, fields: Iterator[object]) -> None:
    for field in fields:
        values = field_values.get()
        key = (id(owner), id(field))
        if values is not None and key in values:
            value = values[key]
            if not isinstance(value, NativeFieldValue):
                values[key] = ThreadFieldValue(value)
