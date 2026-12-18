"""Resolve available annotations when a supplied type is unavailable."""

import builtins
import sys
from inspect import signature
from types import FunctionType, ModuleType
from typing import Annotated, ForwardRef, no_type_check

import pytest

from fastsprout.core import DependencyInjector
from fastsprout.core.depends import inject_depends
from fastsprout.core.depends.annotations import signature_hints


def broken_metadata() -> object:
    raise NameError("annotation failed")


def example_metadata() -> str:
    return "metadata"


class TestConditionalSuppliedType:
    @pytest.mark.parametrize("enabled", [False, True])
    def test_missing_qualified_type_in_conditional(
        self, enabled: bool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        monkeypatch.setitem(globals(), "condition_enabled", enabled)
        monkeypatch.setitem(globals(), "types_ns", ModuleType("types_ns"))

        class Provider:
            def __init__(self, value: object) -> None:
                self.value = value

        annotation = "types_ns.Missing if condition_enabled else int"
        Provider.__init__.__annotations__["value"] = annotation

        # when
        bound = DependencyInjector().inject(Provider, (object(),), {})

        # then
        assert bound.signature.parameters["value"].annotation == (
            annotation if enabled else int
        )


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


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_custom_signature_accepts_an_unavailable_supplied_type(
    asynchronous: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def metadata() -> str:
        calls.append("evaluated")
        return "metadata"

    monkeypatch.setitem(globals(), "example_metadata", metadata)

    def provider(number: int, value: object) -> int:
        return number

    native = signature(provider)
    parameters = [
        native.parameters["number"].replace(
            annotation="Annotated[int, example_metadata()]"
        ),
        native.parameters["value"].replace(annotation="MissingType"),
    ]
    vars(provider)["__signature__"] = native.replace(parameters=parameters)
    bound = (
        await inject_depends.ainject(provider, (1, object()), {})
        if asynchronous
        else inject_depends.inject(provider, (1, object()), {})
    )

    assert (
        bound.signature.parameters["number"].annotation
        == Annotated[int, "metadata"]
    )
    assert bound.signature.parameters["value"].annotation == "MissingType"
    assert calls == ["evaluated"]


@pytest.mark.parametrize("custom_signature", [False, True])
def test_supplied_argument_can_have_an_unavailable_forward_ref(
    custom_signature: bool,
) -> None:
    def provider(value: object) -> None:
        pass

    annotation = ForwardRef("MissingType")
    if custom_signature:
        native = signature(provider)
        parameter = native.parameters["value"].replace(annotation=annotation)
        vars(provider)["__signature__"] = native.replace(parameters=[parameter])
    else:
        provider.__annotations__["value"] = annotation

    bound = inject_depends.inject(provider, (object(),), {})
    assert bound.signature.parameters["value"].annotation is annotation


def test_forward_ref_with_a_module_uses_that_module(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    external = ModuleType("external_annotation_contract")
    vars(external)["ExternalType"] = int
    monkeypatch.setitem(sys.modules, external.__name__, external)

    def provider(value: object, other: object) -> None:
        pass

    provider.__annotations__["value"] = ForwardRef(
        "ExternalType", module=external.__name__
    )
    provider.__annotations__["other"] = "MissingType"
    bound = inject_depends.inject(provider, (object(), object()), {})
    assert bound.signature.parameters["value"].annotation is int


def test_forward_ref_to_none_is_resolved() -> None:
    def provider(value: object) -> None:
        pass

    provider.__annotations__["value"] = ForwardRef("None")
    bound = inject_depends.inject(provider, (None,), {})
    assert bound.signature.parameters["value"].annotation is type(None)


@pytest.mark.parametrize(
    ("annotation", "message"),
    [
        ("OtherMissing", "OtherMissing"),
        ("Annotated[int, broken_metadata()]", "annotation failed"),
    ],
)
def test_custom_signature_preserves_other_annotation_errors(
    annotation: str, message: str
) -> None:
    def provider(value: object, number: object) -> None:
        pass

    native = signature(provider)
    parameters = [
        native.parameters["value"].replace(annotation="MissingType"),
        native.parameters["number"].replace(annotation=annotation),
    ]
    vars(provider)["__signature__"] = native.replace(parameters=parameters)
    with pytest.raises(NameError, match=message):
        inject_depends.inject(provider, (object(),), {})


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


def test_type_parameter_is_resolved_with_an_unavailable_supplied_type() -> None:
    def provider[T](value: "T", other: object) -> "T":
        return value

    provider.__annotations__["other"] = "MissingType"
    bound = inject_depends.inject(provider, (1, object()), {})
    assert (
        bound.signature.parameters["value"].annotation
        is provider.__type_params__[0]
    )
    hints = signature_hints(
        provider, provider, signature(provider), {"value": 1, "other": object()}
    )
    assert hints["return"] is provider.__type_params__[0]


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
