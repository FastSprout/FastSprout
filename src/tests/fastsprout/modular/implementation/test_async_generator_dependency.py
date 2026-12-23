"""Asynchronous yield dependencies from public action groups."""

from asyncio import CancelledError, Event, create_task, gather
from collections.abc import AsyncIterator

import pytest

from fastsprout.actions import action
from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.interfaces.common import Binding, declare_action
from fastsprout.modular import Facade, Module

from .test_group_method_dependency import Settings

events: list[str] = []


class ResourceGroup:
    async def resource(
        self, settings: Settings = Depends()
    ) -> AsyncIterator[tuple[int, str]]:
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


async def test_async_generator_dependency_uses_exposed_group_and_closes() -> (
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
        events.clear()
        assert [item async for item in public.resources.resource()] == [actual]
        assert events == ["open", "close"]


async def test_async_generator_dependency_closes_after_consumer_failure() -> (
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


async def test_async_generator_dependency_closes_after_cancellation() -> None:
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
async def test_async_generator_dependency_cache(use_cache: bool) -> None:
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


async def test_async_generator_dependency_rejects_ambiguous_groups() -> None:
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


async def test_async_generator_dependency_honors_explicit_provider() -> None:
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


async def test_async_generator_dependencies_stay_in_their_modules() -> None:
    # given
    class Left(Facade):
        resources: ResourceGroup = ResourceGroup()
        consumer: ConsumerService = ConsumerService()

    class Right(Facade):
        resources: ResourceGroup = ResourceGroup()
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
        assert left_result == (id(left.resources), "left")
        assert right_result == (id(right.resources), "right")


async def test_unowned_async_generator_resolves_async_constructor_dependency() -> (
    None
):
    # given
    events.clear()

    async def provide_value() -> AsyncIterator[str]:
        events.append("owner open")
        try:
            yield "provided"
        finally:
            events.append("owner close")

    class DynamicResources:
        def __init__(self, value: str = Depends(provide_value)) -> None:
            self.value = value

        async def resource(self) -> AsyncIterator[str]:
            events.append("resource open")
            try:
                yield self.value
            finally:
                events.append("resource close")

    declare_action(DynamicResources, Binding())

    @action
    async def read(value: str = Depends(DynamicResources.resource)) -> str:
        events.append("consume")
        return value

    # when
    actual = await read()

    # then
    assert actual == "provided"
    assert events == [
        "owner open",
        "resource open",
        "consume",
        "resource close",
        "owner close",
    ]
