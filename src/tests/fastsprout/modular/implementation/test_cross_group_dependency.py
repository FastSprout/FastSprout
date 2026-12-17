"""Dependencies between distinct public action groups."""

from asyncio import gather

import pytest

from fastsprout.actions import action
from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.modular import Facade, Module

from .test_group_method_dependency import (
    ItemsService,
    ReaderService,
    Settings,
    events,
)


@action
class ConsumerService:
    @action
    async def read(
        self, result: tuple[int, str] = Depends(ReaderService.read)
    ) -> tuple[int, str]:
        return result


async def test_method_dependency_from_another_group_uses_exposed_group() -> (
    None
):
    # given
    class PublicConsumer(Facade):
        reader: ReaderService
        consumer: ConsumerService

    # when
    async with Module(PublicConsumer, Settings(value="owned")) as public:
        actual = await public.consumer.read()

        # then
        assert actual == (id(public.reader), "owned")


async def test_method_dependency_rejects_multiple_exposed_receivers() -> None:
    # given
    class PublicConsumer(Facade):
        first: ReaderService = ReaderService()
        second: ReaderService = ReaderService()
        consumer: ConsumerService

    # when
    async with Module(PublicConsumer) as public:
        with pytest.raises(FastSproutError, match=r"multiple.*Reader"):
            await public.consumer.read()


@pytest.mark.parametrize(
    "registry", ["dependency_providers", "dependency_overrides"]
)
async def test_method_dependency_honors_an_explicit_provider(
    registry: str,
) -> None:
    # given
    replacement = ReaderService()

    class PublicConsumer(Facade):
        first: ReaderService = ReaderService()
        second: ReaderService = ReaderService()
        consumer: ConsumerService

    def configure(injector: DependencyInjector) -> None:
        getattr(injector, registry)[ReaderService] = lambda: replacement

    # when
    async with Module(PublicConsumer, configure=configure) as public:
        actual = await public.consumer.read()

        # then
        assert actual == (id(replacement), "default")


async def test_method_dependency_treats_group_aliases_as_one_receiver() -> None:
    # given
    reader = ReaderService()

    class PublicConsumer(Facade):
        first: ReaderService = reader
        second: ReaderService = reader
        consumer: ConsumerService

    # when
    async with Module(PublicConsumer) as public:
        actual = await public.consumer.read()

        # then
        assert actual == (id(reader), "default")


async def test_cross_group_dependencies_stay_in_their_module() -> None:
    # given
    class Left(Facade):
        reader: ReaderService = ReaderService()
        consumer: ConsumerService = ConsumerService()

    class Right(Facade):
        reader: ReaderService = ReaderService()
        consumer: ConsumerService = ConsumerService()

    # when
    async with (
        Module(Left, Settings(value="left")) as left,
        Module(Right, Settings(value="right")) as right,
    ):
        left_result, right_result = await gather(
            left.consumer.read(), right.consumer.read()
        )

        # then
        assert left_result == (id(left.reader), "left")
        assert right_result == (id(right.reader), "right")


@action
class ItemConsumerService:
    @action
    async def read(
        self,
        first: tuple[int, int] = Depends(ItemsService.read),
        second: tuple[int, int] = Depends(ItemsService.read),
    ) -> tuple[tuple[int, int], tuple[int, int]]:
        return first, second


async def test_cross_group_dependency_preserves_invocation_cache() -> None:
    # given
    events.clear()

    class Inventory(Facade):
        items: ItemsService
        consumer: ItemConsumerService

    # when
    async with Module(Inventory) as inventory:
        first, second = await inventory.consumer.read()

        # then
        assert first == second == (id(inventory.items), 7)
        assert inventory.items.calls == 1
        assert events == ["open", "close"]
