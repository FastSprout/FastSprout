"""Yield dependencies from other public action groups."""

from asyncio import CancelledError, Event, create_task
from collections.abc import Iterator

import pytest

from fastsprout.actions import action
from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.interfaces.common import Binding, declare_action
from fastsprout.modular import Facade, Module

from .test_group_method_dependency import Settings

events: list[str] = []


class ResourceGroup:
    def resource(
        self, settings: Settings = Depends()
    ) -> Iterator[tuple[int, str]]:
        events.append("open")
        try:
            yield id(self), settings.value
        except ValueError:
            events.append("error")
            raise
        finally:
            events.append("close")


declare_action(ResourceGroup, Binding())


@action
class ConsumerService:
    @action
    async def read(
        self, value: tuple[int, str] = Depends(ResourceGroup.resource)
    ) -> tuple[int, str]:
        events.append("consume")
        return value

    @action
    async def fail(
        self, value: tuple[int, str] = Depends(ResourceGroup.resource)
    ) -> None:
        events.append("consume")
        raise ValueError(value)


async def test_sync_generator_dependency_uses_exposed_group_and_closes() -> (
    None
):
    # given
    events.clear()

    class Public(Facade):
        resources: ResourceGroup
        consumer: ConsumerService

    # when
    async with Module(Public, Settings(value="owned")) as public:
        actual = await public.consumer.read()

        # then
        assert actual == (id(public.resources), "owned")
        assert events == ["open", "consume", "close"]


async def test_sync_generator_dependency_closes_after_consumer_failure() -> (
    None
):
    # given
    events.clear()

    class Public(Facade):
        resources: ResourceGroup
        consumer: ConsumerService

    # when
    async with Module(Public) as public:
        with pytest.raises(ValueError):
            await public.consumer.fail()

        # then
        assert events == ["open", "consume", "error", "close"]


async def test_sync_generator_dependency_closes_after_cancellation() -> None:
    # given
    events.clear()
    started = Event()

    @action
    class WaitingConsumerService:
        @action
        async def wait(
            self, value: tuple[int, str] = Depends(ResourceGroup.resource)
        ) -> None:
            started.set()
            await Event().wait()

    class Public(Facade):
        resources: ResourceGroup
        consumer: WaitingConsumerService

    # when
    async with Module(Public) as public:
        task = create_task(public.consumer.wait())
        await started.wait()
        task.cancel()
        with pytest.raises(CancelledError):
            await task

        # then
        assert events == ["open", "close"]


@pytest.mark.parametrize("use_cache", [True, False])
async def test_sync_generator_dependency_cache(use_cache: bool) -> None:
    # given
    events.clear()

    @action
    class DoubleConsumerService:
        @action
        async def read(
            self,
            first: tuple[int, str] = Depends(
                ResourceGroup.resource, use_cache=use_cache
            ),
            second: tuple[int, str] = Depends(
                ResourceGroup.resource, use_cache=use_cache
            ),
        ) -> bool:
            return first is second

    class Public(Facade):
        resources: ResourceGroup
        consumer: DoubleConsumerService

    # when
    async with Module(Public) as public:
        actual = await public.consumer.read()

        # then
        assert actual is use_cache
        assert events == (
            ["open", "close"]
            if use_cache
            else ["open", "open", "close", "close"]
        )


async def test_sync_generator_dependency_rejects_ambiguous_groups() -> None:
    # given
    class Public(Facade):
        first: ResourceGroup = ResourceGroup()
        second: ResourceGroup = ResourceGroup()
        consumer: ConsumerService

    # when
    async with Module(Public) as public:
        # then
        with pytest.raises(FastSproutError, match=r"multiple.*ResourceGroup"):
            await public.consumer.read()


async def test_sync_generator_dependency_honors_explicit_provider() -> None:
    # given
    replacement = ResourceGroup()

    class Public(Facade):
        first: ResourceGroup = ResourceGroup()
        second: ResourceGroup = ResourceGroup()
        consumer: ConsumerService

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[ResourceGroup] = lambda: replacement

    # when
    async with Module(Public, configure=configure) as public:
        actual = await public.consumer.read()

        # then
        assert actual == (id(replacement), "default")
