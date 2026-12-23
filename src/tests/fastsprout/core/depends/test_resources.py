import asyncio
from collections.abc import AsyncGenerator, Generator
from contextlib import AsyncExitStack, aclosing
from gc import collect
from weakref import ref

import pytest

from fastsprout.core import (
    DependencyInjector,
    Depends,
    FastSproutError,
    dataclass,
    inject_depends,
)
from fastsprout.core.depends.invocation import (
    stream_dependencies,
    with_dependencies,
)
from fastsprout.core.depends.scope import (
    current_dependency_cache,
    dependency_resources,
    invocation_scope,
    resolve_sync_yield,
)
from fastsprout.testing.core import given, then, when


def test_unhashable_provider_is_released_with_its_cache() -> None:
    @dataclass
    class Provider:
        value: int

        def __call__(self) -> int:
            return self.value

    with invocation_scope(isolate=True):
        provider = Provider(42)
        reference = ref(provider)
        assert DependencyInjector().resolve(Depends(provider), int) == 42
        del provider
        collect()
        assert reference() is not None

    collect()
    assert reference() is None


class TestMissingResourceScope:
    @given("an unopened asynchronous resource")
    def resource(self) -> AsyncGenerator[int, None]:
        async def values() -> AsyncGenerator[int, None]:
            yield 7

        return values()

    @when("the resource is resolved outside an invocation")
    async def resolved(
        self, resource: AsyncGenerator[int, None]
    ) -> RuntimeError | None:
        try:
            await DependencyInjector().aresolve(Depends(lambda: resource), int)
        except RuntimeError as error:
            return error
        finally:
            await resource.aclose()
        return None

    @then("resource resolution requires an owner for cleanup")
    def test_missing_scope(self, resolved: RuntimeError | None) -> None:
        assert isinstance(resolved, RuntimeError)
        assert isinstance(resolved, FastSproutError)
        assert "require an async invocation" in str(resolved)


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_injector_reports_missing_resource_scope(
    asynchronous: bool,
) -> None:
    # given
    entered: list[str] = []

    def sync_resource() -> Generator[int, None, None]:
        entered.append("opened")
        yield 7

    async def async_resource() -> AsyncGenerator[int, None]:
        entered.append("opened")
        yield 7

    resource = async_resource if asynchronous else sync_resource

    # when
    with pytest.raises(
        FastSproutError, match="require an async invocation"
    ) as error:
        await DependencyInjector().aresolve(Depends(resource), int)

    # then
    assert isinstance(error.value, RuntimeError)
    assert not entered


async def test_async_yield_provider_closes_after_invocation() -> None:
    calls: list[str] = []

    async def resource() -> AsyncGenerator[int, None]:
        calls.append("open")
        try:
            yield 7
        finally:
            calls.append("close")

    @with_dependencies
    async def read(value: int = Depends(resource)) -> int:
        calls.append("read")
        return value

    assert await read() == 7
    assert calls == ["open", "read", "close"]


async def test_sync_yield_provider_receives_action_exception() -> None:
    calls: list[str] = []

    def resource() -> Generator[int, None, None]:
        try:
            yield 7
        except ValueError:
            calls.append("rollback")
            raise
        else:
            calls.append("commit")

    @with_dependencies
    async def execute(value: int = Depends(resource)) -> int:
        raise ValueError("Abort")

    with pytest.raises(ValueError, match="Abort"):
        await execute()
    assert calls == ["rollback"]


async def test_injected_resource_is_cached_and_closed_per_invocation() -> None:
    calls: list[str] = []

    def resource() -> Generator[int, None, None]:
        calls.append("open")
        try:
            yield 7
        finally:
            calls.append("close")

    @inject_depends
    async def execute(
        first: int = Depends(resource), second: int = Depends(resource)
    ) -> int:
        calls.append("execute")
        return first + second

    assert await execute() == 14
    assert calls == ["open", "execute", "close"]
    assert await execute() == 14
    assert calls == ["open", "execute", "close"] * 2


class TestStreamResources:
    async def test_native_stream_can_recover_from_consumer_error(self) -> None:
        closed: list[bool] = []
        failure = ValueError("consumer retries")

        def resource() -> Generator[int, None, None]:
            try:
                yield 7
            finally:
                closed.append(True)

        @stream_dependencies
        async def values(
            value: int = Depends(resource),
        ) -> AsyncGenerator[int, None]:
            try:
                yield value
            except ValueError as error:
                assert error is failure
                yield value + 1

        async with aclosing(values()) as stream:
            assert await anext(stream) == 7
            assert await stream.athrow(failure) == 8
            assert not closed
        assert closed == [True]

    @pytest.mark.parametrize("suppress", [False, True])
    @pytest.mark.parametrize("error_type", [ValueError, asyncio.CancelledError])
    async def test_consumer_error_reaches_the_resource(
        self, suppress: bool, error_type: type[BaseException]
    ) -> None:
        # given
        calls: list[str] = []

        def resource() -> Generator[int, None, None]:
            try:
                yield 7
            except error_type:
                calls.append("rollback")
                if not suppress:
                    raise
            finally:
                calls.append("close")

        @stream_dependencies
        async def read(
            value: int = Depends(resource),
        ) -> AsyncGenerator[int, None]:
            yield value

        # when
        async with aclosing(read()) as stream:
            first = await anext(stream)
            with pytest.raises(StopAsyncIteration if suppress else error_type):
                await stream.athrow(error_type("abort"))

        # then
        assert first == 7
        assert calls == ["rollback", "close"]


async def test_suspended_stream_does_not_leak_its_scope() -> None:
    # given
    @stream_dependencies
    async def read() -> AsyncGenerator[int, None]:
        assert current_dependency_cache() is not None
        assert dependency_resources.get() is not None
        yield 7

    # when
    async with aclosing(read()) as stream:
        value = await anext(stream)
        cache = current_dependency_cache()
        resources = dependency_resources.get()

    # then
    assert value == 7
    assert cache is None
    assert resources is None


def test_synchronous_dependency_can_close_without_an_event_loop() -> None:
    closed = []

    def resource() -> Generator[int, None, None]:
        try:
            yield 3
        finally:
            closed.append(True)

    resources = AsyncExitStack()
    assert resolve_sync_yield(resource(), resources) == 3
    assert not closed
    asyncio.run(resources.aclose())

    assert closed == [True]
