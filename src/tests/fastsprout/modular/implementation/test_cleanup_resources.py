"""Resource lifetimes inside module cleanup actions."""

import asyncio
from collections.abc import AsyncIterator, Callable, Iterator

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.core import Depends, FastSproutError
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    value: str = "default"


@action
async def read(settings: Settings = Depends()) -> str:
    return settings.value


class Public(Facade):
    def __init__(self, value: str = Depends()) -> None:
        self.value = value


def async_resources(
    seen: list[str],
) -> tuple[Callable[[], AsyncIterator[str]], Callable[[], AsyncIterator[str]]]:
    async def observer() -> AsyncIterator[str]:
        try:
            yield "observer"
        except BaseException:
            seen.append("rollback")
            raise
        seen.append("commit")

    async def suppressor() -> AsyncIterator[str]:
        try:
            yield "suppressor"
        except BaseException:
            seen.append("suppressed")

    return observer, suppressor


def sync_resources(
    seen: list[str],
) -> tuple[Callable[[], Iterator[str]], Callable[[], Iterator[str]]]:
    def observer() -> Iterator[str]:
        try:
            yield "observer"
        except BaseException:
            seen.append("rollback")
            raise
        seen.append("commit")

    def suppressor() -> Iterator[str]:
        try:
            yield "suppressor"
        except BaseException:
            seen.append("suppressed")

    return observer, suppressor


class TestCleanupResources:
    @pytest.mark.parametrize("asynchronous", [False, True])
    async def test_grouped_cancellation_reaches_all_resources(
        self, asynchronous: bool
    ) -> None:
        # given
        seen: list[str] = []
        observer, suppressor = (
            async_resources(seen) if asynchronous else sync_resources(seen)
        )
        failure = BaseExceptionGroup(
            "task group failed",
            [
                ValueError("cleanup failed"),
                BaseExceptionGroup("child", [asyncio.CancelledError()]),
            ],
        )

        class ResourcePublic(Facade):
            def __init__(
                self,
                first: str = Depends(observer),
                second: str = Depends(suppressor),
            ) -> None:
                self.first = first
                self.second = second

        # when
        with pytest.raises(BaseExceptionGroup) as caught:
            async with Module(ResourcePublic):
                raise failure

        # then
        assert caught.value is failure
        assert seen == ["suppressed", "rollback"]

    async def test_failed_action_closes_its_resources(self) -> None:
        # given
        events: list[str] = []

        async def nested(settings: Settings = Depends()) -> AsyncIterator[str]:
            events.append(f"open:{settings.value}")
            try:
                yield settings.value
            finally:
                events.append("close")

        @action
        async def cleanup(value: str = Depends(nested)) -> None:
            events.append(f"action:{value}")
            raise FastSproutError("Cleanup failed")

        async def resource() -> AsyncIterator[str]:
            yield "resource"
            await cleanup()

        @action
        async def caller() -> tuple[list[str], str]:
            with pytest.raises(FastSproutError, match="Cleanup failed"):
                async with Module(
                    Public,
                    Settings(value="module"),
                    configure=lambda injector: (
                        injector.dependency_providers.update({str: resource})
                    ),
                ):
                    pass
            return events.copy(), await read()

        # when
        observed, current = await caller()

        # then
        assert observed == ["open:module", "action:module", "close"]
        assert current == "default"

    async def test_parallel_cleanup_uses_each_module_settings(self) -> None:
        # given
        first, second = asyncio.Event(), asyncio.Event()
        values: list[str] = []

        async def resource() -> AsyncIterator[str]:
            yield "resource"
            if not first.is_set():
                first.set()
                await second.wait()
            else:
                second.set()
            values.append(await read())

        class ResourcePublic(Facade):
            def __init__(self, value: str = Depends(resource)) -> None:
                self.value = value

        async def run(value: str) -> None:
            async with Module(ResourcePublic, Settings(value=value)):
                pass

        # when
        await asyncio.wait_for(
            asyncio.gather(run("first"), run("second")), timeout=5
        )

        # then
        assert sorted(values) == ["first", "second"]
        assert await read() == "default"

    @pytest.mark.parametrize("asynchronous", [False, True])
    async def test_failed_startup_reaches_all_resources(
        self, asynchronous: bool
    ) -> None:
        # given
        seen: list[str] = []
        observer, suppressor = (
            async_resources(seen) if asynchronous else sync_resources(seen)
        )

        class Broken(Facade):
            def __init__(
                self,
                first: str = Depends(observer),
                second: str = Depends(suppressor),
            ) -> None:
                raise FastSproutError("Startup failed")

        # when
        with pytest.raises(FastSproutError, match="Startup failed"):
            async with Module(Broken):
                raise AssertionError("Module started")

        # then
        assert seen == ["suppressed", "rollback"]

    @pytest.mark.parametrize("asynchronous", [False, True])
    async def test_cancellation_reaches_all_resources(
        self, asynchronous: bool
    ) -> None:
        # given
        seen: list[str] = []
        running = asyncio.Event()
        observer, suppressor = (
            async_resources(seen) if asynchronous else sync_resources(seen)
        )

        class ResourcePublic(Facade):
            def __init__(
                self,
                first: str = Depends(observer),
                second: str = Depends(suppressor),
            ) -> None:
                self.first = first
                self.second = second

        async def run() -> None:
            async with Module(ResourcePublic):
                running.set()
                await asyncio.Event().wait()

        task = asyncio.create_task(run())
        await running.wait()

        # when
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

        # then
        assert seen == ["suppressed", "rollback"]
