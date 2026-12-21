"""Resolve supplied annotations with Python 3.13 builtins semantics."""

import builtins
from types import FunctionType, SimpleNamespace

import pytest

import fastsprout.core.depends.hint_shapes as hint_shapes


@pytest.mark.parametrize("namespace", [builtins, None])
def test_unavailable_supplied_type(
    namespace: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    def provider(value: object) -> None:
        pass

    custom = FunctionType(provider.__code__, {"__builtins__": namespace})
    custom.__annotations__ = {"value": "MissingType"}
    monkeypatch.setattr(
        hint_shapes, "sys", SimpleNamespace(version_info=(3, 13))
    )

    # when
    annotations = hint_shapes.without_unavailable_supplied(
        custom, {"value": object()}, {}
    )

    # then
    assert annotations == ({} if namespace is builtins else None)
