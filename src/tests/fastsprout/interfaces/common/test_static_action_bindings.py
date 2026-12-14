"""Static action decoration preserves interface metadata."""

from fastsprout.actions import action
from fastsprout.core import Depends
from fastsprout.interfaces.common import Binding, Operation, bindings, operation
from fastsprout.interfaces.common.declaration import (
    OperationBinding,
    declare_action,
)
from fastsprout.modular import Facade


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

        @operation(Operation.QUERY)
        @staticmethod
        async def fourth() -> int:
            return 4

    declare_action(Group, Binding())
    group = Group()

    # when
    members = (group.first, group.second, group.third, group.fourth)
    values = [await member() for member in members]
    declarations = [tuple(bindings(member)) for member in members]

    # then
    assert values == [1, 2, 3, 4]
    assert [len(items) for items in declarations] == [1, 1, 2, 1]
    assert all(
        isinstance(item, OperationBinding) and item.value == Operation.QUERY
        for items in declarations
        for item in items
    )


async def test_facade_keeps_dependencies_on_an_existing_static_action() -> None:
    # given
    checks: list[str] = []

    async def authorize() -> None:
        checks.append("authorized")

    @action(dependencies=[Depends(authorize)])
    async def read() -> int:
        return 12

    class Catalog(Facade):
        price = operation(Operation.QUERY)(staticmethod(read))

    # when
    result = await Catalog().price()

    # then
    assert result == 12
    assert checks == ["authorized"]
    assert len(tuple(bindings(Catalog.price))) == 1


def test_facade_preserves_static_builtin_descriptor() -> None:
    # given
    count = operation(Operation.QUERY)(staticmethod(len))

    class Catalog(Facade):
        size = count

    # when
    result = Catalog().size([1, 2])

    # then
    assert result == 2
    assert vars(Catalog)["size"] is count
