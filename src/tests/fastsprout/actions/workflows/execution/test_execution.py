import pytest

from fastsprout.actions.workflows.execution import execute
from fastsprout.core.exceptions import FastSproutError

from ..types.common import AmountSchema


async def test_execute_rejects_non_schema_input_at_runtime() -> None:
    async def first(value: AmountSchema) -> AmountSchema:
        return value

    with pytest.raises(
        TypeError, match="Workflow input must be a Schema"
    ) as error:
        async for _ in execute(first, 123):
            pytest.fail("Invalid input produced a result")
    assert isinstance(error.value, FastSproutError)
