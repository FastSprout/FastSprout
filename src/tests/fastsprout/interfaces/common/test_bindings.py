"""Interface metadata on native actions."""

from fastsprout.actions import action
from fastsprout.core import Depends
from fastsprout.interfaces.common import (
    Binding,
    Operation,
    bindings,
    declare_action,
    operation,
)
from fastsprout.interfaces.common.declaration import OperationBinding


async def test_operation_describes_a_native_action() -> None:
    # given
    @operation(Operation.QUERY)
    @action
    async def find(value: int) -> int:
        return value

    # when
    result = await find(7)
    metadata = list(bindings(find))

    # then
    assert result == 7
    assert len(metadata) == 1
    assert isinstance(metadata[0], OperationBinding)
    assert metadata[0].value == Operation.QUERY


async def test_operation_describes_a_group() -> None:
    # given
    @operation(Operation.QUERY)
    @action
    class Group:
        async def find(self) -> int:
            return 7

    # when
    result = await Group().find()
    metadata = list(bindings(Group))

    # then
    assert result == 7
    assert len(metadata) == 1
    assert isinstance(metadata[0], OperationBinding)
    assert metadata[0].value == Operation.QUERY


async def test_declaring_an_async_function_creates_an_action() -> None:
    # given
    def provide() -> int:
        return 7

    async def find(value: int = Depends(provide)) -> int:
        return value

    binding = Binding()

    # when
    declared = declare_action(find, binding)
    result = await declared()

    # then
    assert result == 7
    assert list(bindings(declared)) == [binding]


async def test_declaring_an_existing_action_keeps_it() -> None:
    # given
    @action
    async def find() -> int:
        return 7

    binding = Binding()

    # when
    declared = declare_action(find, binding)

    # then
    assert declared is find
    assert list(bindings(declared)) == [binding]
