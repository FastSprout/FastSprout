import asyncio
from collections.abc import Callable
from typing import Literal

import pytest

from fastsprout.core import (
    Context,
    FastSproutError,
    Schema,
    dataclass,
    inject_depends,
)
from fastsprout.core.context import ContextClass, current_context
from fastsprout.core.depends.resolver import SchemaProvider
from fastsprout.core.depends.scope import invocation_scope
from fastsprout.testing.core import given, then, when


@dataclass
class Request(Schema):
    name: str


class Other(Schema): ...


class TestContext:
    @given("a recorder of context provider calls")
    def calls(self) -> list[str]:
        return []

    @given("a context provider returning the request schema")
    def provider(self, calls: list[str]) -> Callable[[], Request]:
        def provide() -> Request:
            calls.append("provide")
            return Request("request")

        return provide

    @when(
        "a context value is resolved twice and then requested without a provider"
    )
    async def resolved(
        self,
        asynchronous: bool,
        calls: list[str],
        provider: Callable[[], Request],
    ) -> tuple[Request, Request, Request, list[str]]:
        def resolve(provider: SchemaProvider) -> Schema:
            value = provider()
            assert isinstance(value, Schema)
            return value

        async def aresolve(provider: SchemaProvider) -> Schema:
            value = provider()
            assert isinstance(value, Schema)
            return value

        marker = ContextClass(provider)
        with invocation_scope():
            if asynchronous:
                first = await marker.aresolve(Request, aresolve)
                second = await marker.aresolve(Request, aresolve)
                cached = await ContextClass().aresolve(Request, aresolve)
            else:
                default: Request = Context(provider)

                @inject_depends
                def read(value: Request = default) -> Request:
                    return value

                first = read()
                second = marker.resolve(Request, resolve)
                cached = ContextClass().resolve(Request, resolve)
        return first, second, cached, calls

    @pytest.mark.parametrize("asynchronous", [False, True])
    @then(
        "context providers run once per invocation and preserve object identity"
    )
    def test_cached(
        self, resolved: tuple[Request, Request, Request, list[str]]
    ) -> None:
        first, second, cached, calls = resolved
        assert first is second is cached
        assert first.name == "request"
        assert calls == ["provide"]

    @when("two concurrent callers request the same context value")
    async def concurrent(
        self, provider: Callable[[], Request]
    ) -> tuple[Request, Request]:
        async def resolve(callback: SchemaProvider) -> Schema:
            await asyncio.sleep(0)
            value = callback()
            assert isinstance(value, Schema)
            return value

        marker = ContextClass(provider)
        with invocation_scope():
            first, second = await asyncio.gather(
                marker.aresolve(Request, resolve),
                marker.aresolve(Request, resolve),
            )
            return first, second

    @then("concurrent resolution shares one provider execution and one value")
    def test_concurrent(
        self, concurrent: tuple[Request, Request], calls: list[str]
    ) -> None:
        assert concurrent[0] is concurrent[1]
        assert calls == ["provide"]

    @when("a context is requested without a provider or with the wrong type")
    async def rejected(
        self,
        problem: Literal["missing", "wrong"],
        asynchronous: bool,
    ) -> RuntimeError | LookupError | TypeError | None:
        def resolve(provider: SchemaProvider) -> Schema:
            value = provider()
            assert isinstance(value, Schema)
            return value

        async def aresolve(provider: SchemaProvider) -> Schema:
            value = provider()
            assert isinstance(value, Schema)
            return value

        marker = ContextClass(Other if problem == "wrong" else None)

        try:
            with invocation_scope():
                if asynchronous:
                    await marker.aresolve(Request, aresolve)
                else:
                    marker.resolve(Request, resolve)
        except (RuntimeError, LookupError, TypeError) as error:
            return error
        return None

    @pytest.mark.parametrize("asynchronous", [False, True])
    @pytest.mark.parametrize(
        "problem, expected",
        [
            ("missing", LookupError),
            ("wrong", TypeError),
        ],
    )
    @then("invalid context requests raise a clear error")
    def test_rejected(
        self,
        rejected: RuntimeError | LookupError | TypeError | None,
        expected: type[RuntimeError] | type[LookupError] | type[TypeError],
    ) -> None:
        assert isinstance(rejected, expected)
        assert isinstance(rejected, FastSproutError)
        if expected is TypeError:
            assert "Request" in str(rejected)
            assert "Other" in str(rejected)

    @when("context is accessed without an invocation")
    def outside_scope(self) -> RuntimeError | None:
        try:
            current_context()
        except RuntimeError as error:
            return error
        return None

    @then("context requires an active invocation")
    def test_outside_scope(self, outside_scope: RuntimeError | None) -> None:
        assert isinstance(outside_scope, RuntimeError)
        assert isinstance(outside_scope, FastSproutError)
        assert "action invocation" in str(outside_scope)

    @when("a context provider recursively requests its own type")
    async def circular(self, asynchronous: bool) -> RuntimeError | None:
        marker = ContextClass(Request)

        def resolve(provider: SchemaProvider) -> Schema:
            return marker.resolve(Request, resolve)

        async def aresolve(provider: SchemaProvider) -> Schema:
            return await marker.aresolve(Request, aresolve)

        try:
            with invocation_scope():
                if asynchronous:
                    await marker.aresolve(Request, aresolve)
                else:
                    marker.resolve(Request, resolve)
        except RuntimeError as error:
            return error
        return None

    @pytest.mark.parametrize("asynchronous", [False, True])
    @then("circular context resolution fails before acquiring the same lock")
    def test_circular(self, circular: RuntimeError | None) -> None:
        assert isinstance(circular, RuntimeError)
        assert isinstance(circular, FastSproutError)
        assert "Circular context" in str(circular)

    def test_synchronous_provider_can_retry_after_failure(self) -> None:
        # given
        marker = ContextClass(Request)
        attempts = 0

        def resolve(provider: SchemaProvider) -> Schema:
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise FastSproutError("provider failed")
            value = provider("recovered")
            assert isinstance(value, Schema)
            return value

        # when
        with invocation_scope():
            with pytest.raises(FastSproutError, match="provider failed"):
                marker.resolve(Request, resolve)
            result = marker.resolve(Request, resolve)

        # then
        assert result.name == "recovered"

    @pytest.mark.parametrize("error", [FastSproutError, asyncio.CancelledError])
    async def test_spawned_task_can_retry_after_provider_fails(  # noqa: C901
        self, error: type[BaseException]
    ) -> None:
        # given
        marker = ContextClass(Request)
        ready = asyncio.Event()
        started = asyncio.Event()
        attempts = 0
        child: asyncio.Task[Request] | None = None

        async def resolve(provider: SchemaProvider) -> Schema:
            nonlocal attempts, child
            attempts += 1
            if attempts == 1:

                async def retry() -> Request:
                    await ready.wait()
                    return await marker.aresolve(Request, resolve)

                child = asyncio.create_task(retry())
                started.set()
                if error is asyncio.CancelledError:
                    await asyncio.Event().wait()
                raise error("provider failed")
            value = provider("recovered")
            assert isinstance(value, Schema)
            return value

        # when
        with invocation_scope():
            parent = asyncio.create_task(marker.aresolve(Request, resolve))
            await started.wait()
            if error is asyncio.CancelledError:
                parent.cancel()
            with pytest.raises(error):
                await parent
            ready.set()
            assert child is not None
            result = await child

        # then
        assert result.name == "recovered"
        assert attempts == 2
