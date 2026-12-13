"""Dependency-aware stream lifecycles."""

from collections.abc import Callable
from inspect import Parameter, signature

__all__ = ["prepare_stream_source"]


def prepare_stream_source(
    function: Callable[..., object],
    source: Callable[..., object],
    wrapper: object,
) -> bool:
    parameters = signature(function, follow_wrapped=False)
    variadic = {Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD}
    forwarding = function is not wrapper and all(
        p.kind in variadic for p in parameters.parameters.values()
    )
    if function is not wrapper and not forwarding:
        vars(source)["__signature__"] = parameters
    return forwarding
