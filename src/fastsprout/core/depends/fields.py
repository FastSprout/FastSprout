"""Keep resolved service dependency fields within their invocation."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

__all__ = [
    "field_scope",
    "field_value",
    "prepare_thread_fields",
    "set_field_value",
    "set_native_field_value",
]

type FieldKey = tuple[int, int]
field_values: ContextVar[dict[FieldKey, object] | None] = ContextVar(
    "fastsprout_dependency_fields", default=None
)


class NativeFieldValue:
    def __init__(self, value: object) -> None:
        self.value = value


class ThreadFieldValue(NativeFieldValue):
    pass


def clear_owner_fields(values: dict[FieldKey, object], owner: object) -> None:
    for key, value in list(values.items()):
        if key[0] == id(owner):
            if isinstance(value, ThreadFieldValue):
                values[key] = value.value
            elif not isinstance(value, NativeFieldValue):
                del values[key]


@contextmanager
def field_scope(
    owner: object | None = None,
) -> Iterator[dict[FieldKey, object]]:
    values = dict(field_values.get() or {})
    if owner is not None:
        clear_owner_fields(values, owner)
    token = field_values.set(values)
    try:
        yield values
    finally:
        field_values.reset(token)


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


def set_native_field_value(owner: object, field: object, value: object) -> None:
    set_field_value(owner, field, NativeFieldValue(value))


def prepare_thread_fields(owner: object, fields: Iterator[object]) -> None:
    for field in fields:
        values = field_values.get()
        key = (id(owner), id(field))
        if values is not None and key in values:
            value = values[key]
            if not isinstance(value, NativeFieldValue):
                values[key] = ThreadFieldValue(value)
