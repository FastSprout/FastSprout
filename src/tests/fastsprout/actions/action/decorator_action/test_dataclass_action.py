"""Actions and groups cannot also be dataclasses."""

import pytest

from fastsprout.actions import Action, Service, action
from fastsprout.core import (
    BaseSchema,
    FastSproutError,
    dataclass,
    typed_pyd_dataclass,
)
from fastsprout.interfaces.rest import rest


def test_action_group_rejects_dataclass() -> None:
    # given
    @dataclass
    class PriceSchema:
        value: int

    # when
    with pytest.raises(FastSproutError, match="cannot be dataclasses") as first:
        action(PriceSchema)
    with pytest.raises(
        FastSproutError, match="cannot be dataclasses"
    ) as second:
        rest(PriceSchema)

    # then
    assert isinstance(first.value, TypeError)
    assert isinstance(second.value, TypeError)


def test_dataclass_rejects_action_group() -> None:
    # given
    @action
    class PricesService:
        pass

    # when
    with pytest.raises(FastSproutError, match="cannot be dataclasses") as first:
        dataclass(PricesService)
    with pytest.raises(
        FastSproutError, match="cannot be dataclasses"
    ) as second:
        typed_pyd_dataclass(PricesService)

    # then
    assert isinstance(first.value, TypeError)
    assert isinstance(second.value, TypeError)


def test_dataclass_rejects_action_and_service_subclasses() -> None:
    # given
    class PricesService(Service):
        pass

    class PricesAction(Action[BaseSchema, BaseSchema]):
        async def __call__(self, value: BaseSchema) -> BaseSchema:
            return value

    # when
    with pytest.raises(FastSproutError, match="cannot be dataclasses") as first:
        dataclass(PricesService)
    with pytest.raises(
        FastSproutError, match="cannot be dataclasses"
    ) as second:
        dataclass(PricesAction)

    # then
    assert isinstance(first.value, TypeError)
    assert isinstance(second.value, TypeError)


@pytest.mark.parametrize("base", [Action, Service])
def test_action_rejects_inherited_dataclass(base: type[object]) -> None:
    # given
    @dataclass
    class PriceSchema:
        value: int

    # when
    with pytest.raises(
        FastSproutError, match="cannot be dataclasses"
    ) as caught:
        type("PricesService", (PriceSchema, base), {})

    # then
    assert isinstance(caught.value, TypeError)
