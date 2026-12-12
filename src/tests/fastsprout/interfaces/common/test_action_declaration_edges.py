"""Preserve native class actions and Python classmethod descriptors."""

from fastsprout.actions import Action
from fastsprout.core import Schema
from fastsprout.interfaces.common import Binding, bindings, declare_action


async def test_declaring_a_class_action_keeps_the_action_type() -> None:
    # given
    class Echo(Action[Schema, Schema]):
        async def __call__(self, value: Schema) -> Schema:
            return value

    binding = Binding()

    # when
    declared = declare_action(Echo, binding)
    value = Schema()
    result = await declared()(value)

    # then
    assert declared is Echo
    assert result is value
    assert list(bindings(declared)) == [binding]


def test_classmethod_can_wrap_a_callable_instance() -> None:
    # given
    class Name:
        def __call__(self, owner: type[object]) -> str:
            return owner.__name__

    class Group:
        name = classmethod(Name())

    # when
    declared = declare_action(Group, Binding())
    result = declared().name()

    # then
    assert result == "Group"
