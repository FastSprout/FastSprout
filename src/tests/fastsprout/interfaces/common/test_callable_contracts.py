from collections.abc import Iterable
from functools import partial, wraps

from fastsprout.actions import action
from fastsprout.interfaces.common import BoundAction
from fastsprout.interfaces.common.implementation.contract import action_contract


class Calculator:
    async def __call__(self, value: int) -> int:
        return value * 2


class Values:
    def __call__(self, start: int) -> Iterable[int]:
        yield start


def test_wrapped_callable_action_keeps_contract() -> None:
    calculator = Calculator()

    @action
    @wraps(calculator)
    async def calculate(value: int) -> int:
        return await calculator(value)

    contract = action_contract(BoundAction(calculate, "calculate", (), ()))
    assert contract.signature.parameters["value"].annotation is int
    assert contract.signature.return_annotation is int


def test_partial_callable_stream_keeps_contract() -> None:
    values = partial(Values(), 1)
    values.__doc__ = "Stream prices."
    contract = action_contract(BoundAction(values, "values", (), ()))
    assert contract.description == "Stream prices."
    assert contract.stream_item is int
    assert not contract.signature.parameters
