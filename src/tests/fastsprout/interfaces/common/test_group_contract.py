"""Operation defaults follow the declared action group hierarchy."""

import inspect
import sys

import pytest

from fastsprout.interfaces.common import (
    Binding,
    BoundAction,
    Operation,
    declare_action,
)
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


@pytest.mark.skipif(sys.version_info < (3, 14), reason="deferred annotations")
def test_group_annotations_follow_python_class_scope() -> None:
    # given
    class Catalog:
        def list(self) -> list[int]:
            return [1]

    # when
    with pytest.raises(TypeError, match="not subscriptable") as native:
        inspect.signature(Catalog.list)
    with pytest.raises(TypeError, match="not subscriptable") as declared:
        declare_action(Catalog, Binding())

    # then
    assert str(declared.value) == str(native.value)
