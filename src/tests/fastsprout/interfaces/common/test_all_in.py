"""One service declaration selects interface groups without importing their SDKs."""

from collections.abc import Callable

import pytest

from fastsprout.actions import action
from fastsprout.core import BaseSchema, FastSproutError
from fastsprout.interfaces.common import Binding, all_in
from fastsprout.interfaces.common.groups import includes
from fastsprout.modular.implementation.exposure import actions


class ResultSchema(BaseSchema):
    value: int


@all_in
class CatalogService:
    @action
    async def read(self) -> ResultSchema:
        return ResultSchema(value=1)


@all_in("network", "console", exclude={"grpc"})
class StockService:
    @action
    async def count(self) -> ResultSchema:
        return ResultSchema(value=2)


async def test_groups() -> None:
    service = CatalogService()
    (read,) = actions(service)
    assert includes(read, "rest") and includes(read, "events")
    assert includes(read, "grpc") and includes(read, "cli")
    assert includes(read, "web") and includes(read, "mcp")
    assert includes(read, "tui")
    assert await service.read() == ResultSchema(value=1)
    (count,) = actions(StockService())
    assert includes(count, "rest") and includes(count, "tui")
    assert not includes(count, "grpc") and not includes(count, "events")
    explicit = Binding()
    override = count._replace(bindings=(explicit,))
    assert includes(override, "grpc", explicit)


@pytest.mark.parametrize("group", ["netwrok", 42])
def test_dynamic_invalid_groups(group: object) -> None:
    decorate: Callable[..., object] = all_in
    with pytest.raises(FastSproutError, match="group"):
        decorate(group)


def test_invalid_exclusion() -> None:
    with pytest.raises(FastSproutError, match="outside selection"):
        all_in("network", exclude={"cli"})


def test_invalid_datas_group() -> None:
    decorate: Callable[..., object] = all_in.datas
    with pytest.raises(FastSproutError, match="explicit subscriptions"):
        decorate("messaging", operations={"list"})
    with pytest.raises(FastSproutError, match="excludes every interface"):
        all_in.datas("console", exclude={"cli", "tui"}, operations={"get"})
