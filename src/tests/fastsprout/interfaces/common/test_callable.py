from collections.abc import Callable
from functools import partial, wraps
from inspect import unwrap

from fastsprout.actions import Action, action
from fastsprout.actions.action.decorator_action import group_action
from fastsprout.actions.action.function_action import (
    FunctionAction,
    GroupFunctionAction,
)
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

    @wraps(partial(target, 1))
    def wrapped_partial() -> int:
        return target(1)

    assert original_function(wrapped_partial) is target
    assert original_function(CallableObject()) is CallableObject.__call__
    assert (
        original_function(CallableObject().__call__) is CallableObject.__call__
    )
    assert original_function(object()) is None


def test_original_function_for_partial_subclass() -> None:
    class WrappedPartial(partial[int]):
        @property
        def func(self) -> Callable[..., int]:
            raise AssertionError("must not execute subclass properties")

    def target(value: int) -> int:
        return value

    assert original_function(WrappedPartial(target, 1)) is target


def test_original_function_follows_grouped_action() -> None:
    # given
    @action
    async def target() -> None:
        pass

    grouped: object = group_action(target)

    # when
    original = original_function(grouped)

    # then
    assert original is unwrap(target)


def test_original_function_follows_nested_grouped_actions() -> None:
    # given
    @action
    async def target() -> None:
        pass

    first = GroupFunctionAction(target.target, source=target)
    second = GroupFunctionAction(target.target, source=first)

    # when
    original = original_function(second)

    # then
    assert original is unwrap(target)


def test_original_function_does_not_execute_action_attribute_hooks() -> None:
    # given
    async def target() -> None:
        pass

    class GuardedAction(FunctionAction[[], None]):
        def __getattribute__(self, name: str) -> object:
            if name in {"__dict__", "__wrapped__", "__class__"}:
                raise AssertionError("must not execute attribute hooks")
            return object.__getattribute__(self, name)

    grouped = GroupFunctionAction(target, source=GuardedAction(target))

    # when
    original = original_function(grouped)

    # then
    assert original is target


def test_original_function_does_not_read_instance_class() -> None:
    class CallableObject:
        def __getattribute__(self, name: str) -> object:
            if name == "__class__":
                raise AssertionError("must not inspect the instance class")
            return object.__getattribute__(self, name)

        def __call__(self) -> None:
            pass

    assert original_function(CallableObject()) is CallableObject.__call__


def test_original_function_does_not_follow_cyclic_wrappers() -> None:
    # given
    def loop() -> None:
        pass

    vars(loop)["__wrapped__"] = loop

    # when
    result = original_function(loop)

    # then
    assert result is None
    vars(loop)["__wrapped__"] = partial(loop)
    assert original_function(loop) is None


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
