"""Report unsupported action-group layouts without hiding user errors."""

import pytest

from fastsprout.actions import action
from fastsprout.core import FastSproutError


class TupleService(tuple):
    __slots__ = ()


class BytesService(bytes):
    __slots__ = ()


class IntegerService(int):
    __slots__ = ()


@pytest.mark.parametrize("group", [TupleService, BytesService, IntegerService])
def test_variable_size_group_reports_framework_type_error(
    group: type[object],
) -> None:
    with pytest.raises(FastSproutError) as caught:
        action(group)

    assert isinstance(caught.value, TypeError)
    assert group.__qualname__ in str(caught.value)


def test_group_metaclass_type_error_is_preserved() -> None:
    error = TypeError("custom metaclass error")

    class RejectingMeta(type):
        def __new__(
            mcls,
            name: str,
            bases: tuple[type, ...],
            namespace: dict[str, object],
        ) -> type:
            if namespace.get("__slots__") == ("__weakref__",):
                raise error
            return super().__new__(mcls, name, bases, namespace)

    class CustomService(metaclass=RejectingMeta):
        __slots__ = ()

    with pytest.raises(TypeError) as caught:
        action(CustomService)

    assert caught.value is error
