import asyncio

import pytest

from fastsprout.core import Context, FastSproutError, Schema, inject_depends


class Request(Schema): ...


class TestContextProviderCycles:
    async def test_provider_awaiting_child_that_needs_itself(self) -> None:
        async def provider() -> Request:
            return await asyncio.create_task(read())

        default: Request = Context(provider)

        @inject_depends
        async def read(value: Request = default) -> Request:
            return value

        with pytest.raises(FastSproutError, match="Circular context") as error:
            await asyncio.wait_for(read(), timeout=1)

        assert isinstance(error.value, RuntimeError)

    @pytest.mark.parametrize("has_provider", [False, True])
    def test_injected_synchronous_provider_cycle(
        self, has_provider: bool
    ) -> None:
        # given
        def provider() -> Request:
            return nested()

        default: Request = Context(provider)
        nested_default: Request = default if has_provider else Context()

        @inject_depends
        def read(value: Request = default) -> Request:
            return value

        @inject_depends
        def nested(value: Request = nested_default) -> Request:
            return value

        # when
        with pytest.raises(FastSproutError, match="Circular context") as error:
            read()

        # then
        assert isinstance(error.value, RuntimeError)

    async def test_sync_request_during_async_provider_cycle(self) -> None:
        # given
        async def provider() -> Request:
            return read()

        default: Request = Context(provider)

        @inject_depends
        def read(value: Request = default) -> Request:
            return value

        @inject_depends
        async def start(value: Request = default) -> Request:
            return value

        # when
        with pytest.raises(FastSproutError, match="Circular context") as error:
            await start()

        # then
        assert isinstance(error.value, RuntimeError)
