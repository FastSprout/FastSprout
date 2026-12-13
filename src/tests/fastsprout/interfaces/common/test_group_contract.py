"""Operation defaults follow the declared action group hierarchy."""

from fastsprout.interfaces.common import BoundAction, Operation
from fastsprout.interfaces.common.declaration import OperationBinding
from fastsprout.interfaces.common.implementation.contract import action_contract


def calculate(value: int) -> int:
    return value * 12


def test_action_inherits_the_nearest_group_operation() -> None:
    # given
    bound = BoundAction(
        calculate,
        "calculate",
        (),
        (),
        (OperationBinding(Operation.QUERY), OperationBinding(Operation.DELETE)),
    )

    # when
    contract = action_contract(bound)

    # then
    assert contract.operation is Operation.QUERY


def test_action_operation_overrides_its_group() -> None:
    # given
    bound = BoundAction(
        calculate,
        "calculate",
        (),
        (OperationBinding(Operation.CREATE),),
        (OperationBinding(Operation.QUERY),),
    )

    # when
    contract = action_contract(bound)

    # then
    assert contract.operation is Operation.CREATE
