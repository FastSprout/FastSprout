"""Call a bound action from named inputs while keeping dependencies private."""

from collections.abc import Awaitable, Callable
from inspect import Parameter, isawaitable, signature

from fastsprout.core import FastSproutError

from ..declaration import BoundAction
from .contract import ActionContract, publish_signature

__all__ = ["named_invocation", "single_result"]


def positional_inputs(
    action: BoundAction, contract: ActionContract
) -> list[str]:
    parameters = contract.signature.parameters.values()
    positional = []
    for parameter in parameters:
        if parameter.kind in (Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD):
            raise FastSproutError(f"Unexpected variadic input on {action.name}")
        if parameter.kind == Parameter.POSITIONAL_ONLY:
            positional.append(parameter.name)
    if (
        positional
        and positional
        != list(signature(action.action).parameters)[: len(positional)]
    ):
        raise FastSproutError(f"Hidden positional dependency on {action.name}")

    return positional


def single_result(
    action: BoundAction, contract: ActionContract
) -> Callable[..., Awaitable[object]]:
    if contract.stream_item is not None:
        raise FastSproutError(f"Expected a single result from {action.name}")
    return named_invocation(action, contract)


def named_invocation(
    action: BoundAction, contract: ActionContract
) -> Callable[..., Awaitable[object]]:
    positional = positional_inputs(action, contract)

    async def invoke(**values: object) -> object:
        args = [values.pop(name) for name in positional]
        result = action.action(*args, **values)
        return await result if isawaitable(result) else result

    publish_signature(invoke, contract.signature)
    return invoke
