"""Interface metadata on native actions."""

from fastsprout.actions import action
from fastsprout.interfaces.common import Operation, bindings, operation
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
