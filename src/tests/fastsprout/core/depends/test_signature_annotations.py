from functools import partial
from inspect import Parameter, Signature, signature
from typing import Annotated

import pytest

from fastsprout.core import Depends
from fastsprout.core.depends import inject_depends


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
