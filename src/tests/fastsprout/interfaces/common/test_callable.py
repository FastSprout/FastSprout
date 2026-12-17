from functools import partial, wraps
from inspect import unwrap

from fastsprout.actions import Action
from fastsprout.core import Schema
from fastsprout.interfaces.common.implementation.callable import (
    original_function,
)


def test_original_function_for_wrapped_callables() -> None:
    def target(value: int) -> int:
        return value

    @wraps(target)
    def wrapper(value: int) -> int:
        return target(value)

    class CallableObject:
        def __call__(self, value: int) -> int:
            return value

    assert original_function(partial(wrapper, 1)) is target
    assert original_function(CallableObject()) is CallableObject.__call__
    assert (
        original_function(CallableObject().__call__) is CallableObject.__call__
    )
    assert original_function(object()) is None


def test_original_function_does_not_follow_cyclic_wrappers() -> None:
    # given
    def loop() -> None:
        pass

    vars(loop)["__wrapped__"] = loop

    # when
    result = original_function(loop)

    # then
    assert result is None


def test_original_function_for_a_callable_class_and_action() -> None:
    # given
    class Meta(type):
        def __call__(cls) -> object:
            return super().__call__()

    class Resource(metaclass=Meta):
        pass

    class Echo(Action[Schema, Schema]):
        async def __call__(self, value: Schema) -> Schema:
            return value

    # when
    metaclass_function = original_function(Resource)
    action_function = original_function(Echo())

    # then
    assert metaclass_function is Meta.__call__
    assert action_function is unwrap(Echo.__call__)
