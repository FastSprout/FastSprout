"""Dependencies between distinct public action groups."""

from asyncio import gather

import pytest

from fastsprout.actions import action
from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.modular import Facade, Module

from .test_group_method_dependency import Items, Reader, Settings, events


@action
class Consumer:
    async def read(
        self, result: tuple[int, str] = Depends(Reader.read)
    ) -> tuple[int, str]:
        return result


async def test_method_dependency_from_another_group_uses_exposed_group() -> (
    None
):
    # given
    class PublicConsumer(Facade):
        reader: Reader
        consumer: Consumer

    # when
    async with Module(PublicConsumer, Settings(value="owned")) as public:
        actual = await public.consumer.read()

        # then
        assert actual == (id(public.reader), "owned")


async def test_method_dependency_rejects_multiple_exposed_receivers() -> None:
    # given
    class PublicConsumer(Facade):
        first: Reader = Reader()
        second: Reader = Reader()
        consumer: Consumer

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
    replacement = Reader()

    class PublicConsumer(Facade):
        first: Reader = Reader()
        second: Reader = Reader()
        consumer: Consumer

    def configure(injector: DependencyInjector) -> None:
        getattr(injector, registry)[Reader] = lambda: replacement

    # when
    async with Module(PublicConsumer, configure=configure) as public:
        actual = await public.consumer.read()

        # then
        assert actual == (id(replacement), "default")


async def test_method_dependency_treats_group_aliases_as_one_receiver() -> None:
    # given
    reader = Reader()

    class PublicConsumer(Facade):
        first: Reader = reader
        second: Reader = reader
        consumer: Consumer

    # when
    async with Module(PublicConsumer) as public:
        actual = await public.consumer.read()

        # then
        assert actual == (id(reader), "default")


async def test_cross_group_dependencies_stay_in_their_module() -> None:
    # given
    class Left(Facade):
        reader: Reader = Reader()
        consumer: Consumer = Consumer()

    class Right(Facade):
        reader: Reader = Reader()
        consumer: Consumer = Consumer()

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
class ItemConsumer:
    async def read(
        self,
        first: tuple[int, int] = Depends(Items.read),
        second: tuple[int, int] = Depends(Items.read),
    ) -> tuple[tuple[int, int], tuple[int, int]]:
        return first, second


async def test_cross_group_dependency_preserves_invocation_cache() -> None:
    # given
    events.clear()

    class Inventory(Facade):
        items: Items
        consumer: ItemConsumer

    # when
    async with Module(Inventory) as inventory:
        first, second = await inventory.consumer.read()

        # then
        assert first == second == (id(inventory.items), 7)
        assert inventory.items.calls == 1
        assert events == ["open", "close"]
