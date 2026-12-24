"""Check actions with generated and explicitly supplied inputs."""

from collections.abc import AsyncIterator, Iterator, Mapping
from inspect import signature
from pathlib import Path
from typing import Annotated

import fastsprout.testing.actions.service as service_testing
from fastsprout.actions import Service, action
from fastsprout.core import Depends
from fastsprout.testing.actions import BaseTestService
from fastsprout.testing.core import pytest
from tests.type_checking import TypeChecker

from .fixtures import PriceRequestSchema, PriceSchema, PricesService


class TestGenerated(BaseTestService[PricesService]):
    async def test_business_rule(self, service: PricesService) -> None:
        # given
        request = PriceRequestSchema(quantity=3)

        # when
        result = await service.calculate(request)

        # then
        assert result.amount == 36


class TestProvided(BaseTestService[PricesService]):
    @pytest.fixture
    def action_inputs(self) -> Mapping[str, Mapping[str, object]]:
        return {"calculate": {"request": PriceRequestSchema(quantity=7)}}


class Shared[S](BaseTestService[S]): ...


class TestInherited(Shared[PricesService]): ...


@action
class DecoratedPricesService:
    @action
    @staticmethod
    async def price(request: PriceRequestSchema) -> PriceSchema:
        return PriceSchema(amount=request.quantity * 12)


class TestDecorated(BaseTestService[DecoratedPricesService]): ...


@pytest.mark.asyncio
async def test_streams_are_checked_and_closed() -> None:
    # given

    closed: list[str] = []

    async def async_values() -> AsyncIterator[PriceSchema]:
        try:
            yield PriceSchema(amount=1)
        finally:
            closed.append("async")

    def values() -> Iterator[PriceSchema]:
        try:
            yield PriceSchema(amount=1)
        finally:
            closed.append("sync")

    # when
    await service_testing.check_output(async_values(), signature(async_values))
    await service_testing.check_output(values(), signature(values))

    # then
    assert closed == ["async", "sync"]


async def stream_action(
    self: object, request: PriceRequestSchema
) -> AsyncIterator[PriceSchema]:
    yield PriceSchema(amount=request.quantity * 12)


class StreamService(Service):
    values = stream_action


class TestStream(BaseTestService[StreamService]): ...


class CatalogService(Service):
    prices: PricesService = Depends()


class TestNested(BaseTestService[CatalogService]): ...


def test_service_contract_typing(type_checker: TypeChecker) -> None:
    type_checker.check(Path(__file__).with_name("service_typing.py.txt"))


class PropertyCatalogService(Service):
    @property
    def prices(self) -> PricesService:
        return PricesService()


class TestPropertyGroup(BaseTestService[PropertyCatalogService]): ...


class AnnotatedCatalogService(Service):
    prices: Annotated[PricesService, Depends()] = Depends()


class TestAnnotatedGroup(BaseTestService[AnnotatedCatalogService]): ...
