"""Static action decoration preserves interface metadata."""

from fastsprout.actions import action
from fastsprout.interfaces.common import Binding, Operation, bindings, operation
from fastsprout.interfaces.common.declaration import (
    OperationBinding,
    declare_action,
)


async def test_static_action_preserves_interface_bindings() -> None:
    # given
    class Group:
        @action
        @operation(Operation.QUERY)
        @staticmethod
        async def first() -> int:
            return 1

        @operation(Operation.QUERY)
        @action
        @staticmethod
        async def second() -> int:
            return 2

        @action
        @operation(Operation.QUERY)
        @operation(Operation.QUERY)
        @staticmethod
        async def third() -> int:
            return 3

    declare_action(Group, Binding())
    group = Group()

    # when
    values = await group.first(), await group.second(), await group.third()
    declarations = tuple(
        tuple(bindings(member))
        for member in (group.first, group.second, group.third)
    )

    # then
    assert values == (1, 2, 3)
    assert tuple(len(items) for items in declarations) == (1, 1, 2)
    assert all(
        isinstance(item, OperationBinding) and item.value == Operation.QUERY
        for items in declarations
        for item in items
    )
