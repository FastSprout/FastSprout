"""Boot propagates failures even when a module resource suppresses them."""

import asyncio
from collections.abc import AsyncIterator, Callable
from typing import NoReturn

import pytest
from pydantic_settings import BaseSettings

from fastsprout.boot import Hostable
from fastsprout.boot.implementation import Boot
from fastsprout.core import Depends, FastSproutError
from fastsprout.modular import Facade, Facadeable, Module, Moduleable


async def resource() -> AsyncIterator[str]:
    try:
        yield "open"
    except BaseException:
        pass


class Provider(Facade):
    def __init__(self, value: str = Depends(resource)) -> None:
        self.value = value


class Broken(Facade):
    def __init__(self) -> None:
        raise FastSproutError("startup failed")


class Adapter:
    def __init__(self, *modules: Moduleable[Facadeable, BaseSettings]) -> None:
        self.modules = modules

    def include(self, *modules: Moduleable[Facadeable, BaseSettings]) -> None:
        self.modules += modules

    async def __call__(self, host: Hostable) -> None:
        raise FastSproutError("adapter failed")


def observing_resource(seen: list[str]) -> Callable[[], AsyncIterator[str]]:
    async def observer() -> AsyncIterator[str]:
        try:
            yield "open"
        except BaseException:
            seen.append("rollback")
            raise
        else:
            seen.append("commit")

    return observer


def suppressing_resource(seen: list[str]) -> Callable[[], AsyncIterator[str]]:
    async def suppressor() -> AsyncIterator[str]:
        try:
            yield "open"
        except BaseException:
            seen.append("suppressed")

    return suppressor


def observed_modules(
    seen: list[str],
) -> tuple[Moduleable[Facadeable, BaseSettings], ...]:
    observer = observing_resource(seen)
    suppressor = suppressing_resource(seen)

    class Observer(Facade):
        def __init__(self, value: str = Depends(observer)) -> None:
            self.value = value

    class Suppressor(Facade):
        def __init__(self, value: str = Depends(suppressor)) -> None:
            self.value = value

    return Module(Observer), Module(Suppressor)


@pytest.mark.parametrize("startup", [False, True])
async def test_failure_reaches_earlier_modules_when_suppressed(
    startup: bool,
) -> None:
    # given
    seen: list[str] = []
    modules = observed_modules(seen)
    if startup:
        modules += (Module(Broken),)

    # when
    with pytest.raises(FastSproutError if startup else ExceptionGroup):
        await Boot(Adapter(*modules)).run()

    # then
    assert seen == ["suppressed", "rollback"]


async def test_cancellation_reaches_earlier_modules_when_suppressed() -> None:
    # given
    seen: list[str] = []
    running = asyncio.Event()

    class WaitingAdapter(Adapter):
        async def __call__(self, host: Hostable) -> None:
            running.set()
            await asyncio.Event().wait()

    task = asyncio.create_task(
        Boot(WaitingAdapter(*observed_modules(seen))).run()
    )
    await running.wait()

    # when
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    # then
    assert seen == ["suppressed", "rollback"]


@pytest.mark.parametrize("startup", [False, True])
async def test_failure_reaches_earlier_resources_in_the_same_module(
    startup: bool,
) -> None:
    # given
    seen: list[str] = []
    observer = observing_resource(seen)
    suppressor = suppressing_resource(seen)

    class Public(Facade):
        def __init__(
            self,
            first: str = Depends(observer),
            second: str = Depends(suppressor),
        ) -> None:
            if startup:
                raise FastSproutError("startup failed")
            self.first = first
            self.second = second

    # when
    with pytest.raises(FastSproutError if startup else ExceptionGroup):
        await Boot(Adapter(Module(Public))).run()

    # then
    assert seen == ["suppressed", "rollback"]


def fail_cleanup() -> NoReturn:
    raise FastSproutError("cleanup failed")


@pytest.mark.parametrize("explicit", [False, True])
async def test_cleanup_error_preserves_startup_error(explicit: bool) -> None:
    # given
    async def broken_resource() -> AsyncIterator[str]:
        try:
            yield "open"
        except FastSproutError as error:
            if explicit:
                raise FastSproutError("cleanup failed") from error
            fail_cleanup()

    class FailedCleanup(Facade):
        def __init__(self, value: str = Depends(broken_resource)) -> None:
            self.value = value

    # when
    with pytest.raises(FastSproutError, match="cleanup failed") as error:
        await Boot(
            Adapter(Module(FailedCleanup), Module(Provider), Module(Broken))
        ).run()

    # then
    original = error.value.__cause__ if explicit else error.value.__context__
    assert isinstance(original, FastSproutError)
    assert str(original) == "startup failed"
