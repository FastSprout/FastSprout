"""Class annotation caching respects provider identity."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from functools import wraps

import pytest

from fastsprout.core import Depends, inject_depends


class EqualMeta(type):
    def __eq__(cls, other: object) -> bool:
        return isinstance(other, EqualMeta)

    def __hash__(cls) -> int:
        return 42


class One: ...


class Two: ...


class First(metaclass=EqualMeta):
    def __init__(self, value: One = Depends()) -> None:
        self.value = value


class Second(metaclass=EqualMeta):
    def __init__(self, value: Two = Depends()) -> None:
        self.value = value


async def test_equal_classes_keep_separate_annotations() -> None:
    # given
    @inject_depends
    async def read(
        first: First = Depends(First, use_cache=False),
        second: Second = Depends(Second, use_cache=False),
    ) -> tuple[First, Second]:
        return first, second

    # when
    first, second = await read()

    # then
    assert type(first.value) is One
    assert type(second.value) is Two


async def test_wrappers_keep_separate_signatures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    class Public:
        def __init__(self, value: One | Two) -> None:
            self.value = value

    def wrap(value_type: type[One] | type[Two]) -> Callable[..., Public]:
        @wraps(Public)
        def wrapper(value: One | Two) -> Public:
            return Public(value)

        parameter = inspect.Parameter(
            "value",
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            annotation=value_type,
            default=Depends(),
        )
        monkeypatch.setattr(
            wrapper,
            "__signature__",
            inspect.Signature([parameter]),
            raising=False,
        )
        return wrapper

    first, second = wrap(One), wrap(Two)

    @inject_depends
    async def read(
        a: object = Depends(first, use_cache=False),
        b: object = Depends(second, use_cache=False),
    ) -> tuple[object, object]:
        return a, b

    # when
    a, b = await read()

    # then
    assert isinstance(a, Public)
    assert isinstance(b, Public)
    assert type(a.value) is One
    assert type(b.value) is Two
