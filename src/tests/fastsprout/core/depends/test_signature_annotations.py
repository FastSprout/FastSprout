from functools import partial
from inspect import Parameter, Signature, signature
from typing import Annotated

import pytest

from fastsprout.core import Depends
from fastsprout.core.depends import inject_depends
from fastsprout.core.depends.annotations import signature_hints


def annotation_failure() -> object:
    raise NameError("annotation failed")


def local_receiver_metadata() -> str:
    return "metadata"


class SharedType:
    pass


GlobalSharedType = SharedType


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "binding", ["function", "partial", "partial_signature"]
)
async def test_custom_signature_drives_dependency_injection(
    binding: str,
) -> None:
    # given
    def source() -> str:
        return "resolved"

    def original(prefix: str, value: str) -> str:
        return prefix + value

    provider = partial(original, "pre-") if binding != "function" else original
    target = provider if binding == "partial_signature" else original
    native = signature(target)
    value = native.parameters["value"].replace(
        annotation=Annotated[str, Depends(source)]
    )
    parameters = [
        value if parameter.name == "value" else parameter
        for parameter in native.parameters.values()
    ]
    vars(target)["__signature__"] = native.replace(parameters=parameters)
    args = ("pre-",) if binding == "function" else ()

    # when
    bound = await inject_depends.ainject(provider, args, {})

    # then
    assert provider(*bound.args, **bound.kwargs) == "pre-resolved"


@pytest.mark.asyncio
async def test_callable_instance_signature_drives_dependency_injection() -> (
    None
):
    # given
    def source() -> str:
        return "resolved"

    class Provider:
        def __call__(self, value: str) -> str:
            return value

    provider = Provider()
    vars(provider)["__signature__"] = Signature(
        [
            Parameter(
                "value",
                Parameter.POSITIONAL_OR_KEYWORD,
                annotation=Annotated[str, Depends(source)],
            )
        ],
        return_annotation=str,
    )
    # when
    bound = await inject_depends.ainject(provider, (), {})

    # then
    assert provider(*bound.args, **bound.kwargs) == "resolved"


def test_partial_annotations_resolve_from_the_original_function() -> None:
    # given
    def original(prefix: str, value: int) -> str:
        return prefix * value

    provider = partial(original, "x")

    # when
    hints = signature_hints(provider, provider, signature(provider))

    # then
    assert hints == {"prefix": str, "value": int, "return": str}


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_supplied_argument_keeps_resolved_annotation(
    asynchronous: bool,
) -> None:
    # given
    def provider(value: "int") -> int:
        return value

    # when
    bound = (
        await inject_depends.ainject(provider, (1,), {})
        if asynchronous
        else inject_depends.inject(provider, (1,), {})
    )

    # then
    assert bound.signature.parameters["value"].annotation is int


def test_supplied_argument_does_not_hide_annotation_errors() -> None:
    # given
    def provider(value: "Annotated[int, annotation_failure()]") -> int:
        return value

    # when
    with pytest.raises(NameError, match="annotation failed") as error:
        inject_depends.inject(provider, (1,), {})

    # then
    assert str(error.value) == "annotation failed"


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_supplied_local_receiver_resolves_without_repeating_metadata(
    asynchronous: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    def metadata() -> str:
        calls.append("evaluated")
        return "metadata"

    monkeypatch.setitem(globals(), "local_receiver_metadata", metadata)

    class LocalReceiver:
        pass

    def provider(
        receiver: "LocalReceiver",
        value: "Annotated[int, local_receiver_metadata()]",
    ) -> int:
        return value

    receiver = LocalReceiver()
    bound = (
        await inject_depends.ainject(provider, (receiver, 1), {})
        if asynchronous
        else inject_depends.inject(provider, (receiver, 1), {})
    )

    assert bound.signature.parameters["receiver"].annotation is LocalReceiver
    assert calls == ["evaluated"]


def test_bound_receiver_does_not_override_a_global_annotation() -> None:
    class SharedType:
        def provider(this, value: "SharedType") -> int:  # noqa: N805
            return 1

    bound = inject_depends.inject(
        SharedType().provider, (GlobalSharedType(),), {}
    )
    assert bound.signature.parameters["value"].annotation is GlobalSharedType
