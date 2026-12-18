"""Resolve available annotations when a supplied type is unavailable."""

import builtins
import sys
from types import FunctionType
from typing import Annotated, no_type_check

import pytest

from fastsprout.core.depends import inject_depends


def broken_metadata() -> object:
    raise NameError("annotation failed")


def example_metadata() -> str:
    return "metadata"


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("annotation", ["MissingType", "'MissingType'"])
async def test_supplied_argument_can_have_an_unavailable_simple_type(
    asynchronous: bool, annotation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def metadata() -> str:
        calls.append("evaluated")
        return "metadata"

    monkeypatch.setitem(globals(), "example_metadata", metadata)

    def provider(
        number: "Annotated[int, example_metadata()]", value: object
    ) -> int:
        return number

    provider.__annotations__["value"] = annotation
    bound = (
        await inject_depends.ainject(provider, (1, object()), {})
        if asynchronous
        else inject_depends.inject(provider, (1, object()), {})
    )

    assert (
        bound.signature.parameters["number"].annotation
        == Annotated[int, "metadata"]
    )
    assert bound.signature.parameters["value"].annotation == annotation
    assert calls == ["evaluated"]


def test_unavailable_supplied_type_does_not_hide_metadata_errors() -> None:
    def provider(
        value: object, number: "Annotated[int, broken_metadata()]"
    ) -> int:
        return number

    provider.__annotations__["value"] = "MissingType"
    with pytest.raises(NameError, match="annotation failed"):
        inject_depends.inject(provider, (object(), 1), {})


def test_no_type_check_does_not_evaluate_annotation_metadata() -> None:
    @no_type_check
    def provider(
        value: object, number: "Annotated[int, broken_metadata()]"
    ) -> int:
        return number

    provider.__annotations__["value"] = "MissingType"
    bound = inject_depends.inject(provider, (object(), 1), {})
    assert bound.arguments["number"] == 1


def test_unavailable_unsupplied_type_still_fails() -> None:
    def provider(value: object, other: object) -> None:
        pass

    provider.__annotations__.update(value="MissingType", other="OtherMissing")
    with pytest.raises(NameError, match="OtherMissing"):
        inject_depends.inject(provider, (object(),), {})


def test_invalid_quoted_annotation_still_fails() -> None:
    def provider(value: object) -> None:
        pass

    provider.__annotations__["value"] = "'MissingType"
    with pytest.raises(SyntaxError):
        inject_depends.inject(provider, (object(),), {})


def test_supplied_type_parameter_is_resolved() -> None:
    def provider[T](value: "T") -> "T":
        return value

    bound = inject_depends.inject(provider, (1,), {})
    assert (
        bound.signature.parameters["value"].annotation
        is provider.__type_params__[0]
    )


def test_supplied_none_annotation_is_resolved() -> None:
    def provider(value: "None") -> None:
        pass

    bound = inject_depends.inject(provider, (None,), {})
    assert bound.signature.parameters["value"].annotation is type(None)


@pytest.mark.parametrize(
    ("namespace", "type_name"),
    [
        (builtins, "int"),
        ({"CustomType": int}, "CustomType"),
        ({"CustomType": int}, "int"),
    ],
)
def test_supplied_type_uses_the_function_builtins(
    namespace: object, type_name: str
) -> None:
    def provider(value: object, other: object) -> None:
        pass

    custom = FunctionType(provider.__code__, {"__builtins__": namespace})
    custom.__annotations__ = {"value": type_name, "other": "MissingType"}
    bound = inject_depends.inject(custom, (object(), object()), {})
    available = namespace is builtins or (type_name == "int") == (
        sys.version_info >= (3, 14)
    )
    assert bound.signature.parameters["value"].annotation == (
        int if available else type_name
    )


def test_invalid_builtins_preserve_the_annotation_error() -> None:
    def provider(value: object) -> None:
        pass

    custom = FunctionType(provider.__code__, {"__builtins__": None})
    custom.__annotations__ = {"value": "MissingType"}
    if sys.version_info < (3, 14):
        with pytest.raises(TypeError):
            inject_depends.inject(custom, (object(),), {})
    else:
        bound = inject_depends.inject(custom, (object(),), {})
        assert bound.signature.parameters["value"].annotation == "MissingType"
