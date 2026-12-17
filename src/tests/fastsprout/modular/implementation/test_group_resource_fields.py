"""Synchronous resource fields on native module action groups."""

import sys
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import nullcontext

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import Service, action
from fastsprout.core import (
    DependencyInjector,
    Depends,
    FastSproutError,
    inject_depends,
)
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    increment: int


@pytest.mark.parametrize("failure", [None, FastSproutError("quote failed")])
async def test_resource_field_uses_its_module_scope(  # noqa: C901
    failure: FastSproutError | None,
) -> None:
    seen: list[tuple[int, BaseException | None]] = []

    def provide(settings: Settings = Depends()) -> Iterator[int]:
        try:
            yield settings.increment
        finally:
            current = inject_depends.resolve(Depends(), Settings)
            seen.append((current.increment, sys.exception()))

    class PricingService(Service):
        value: int = Depends(provide)

        @action
        async def price(self) -> int:
            return self.value

    class Catalog(Facade):
        pricing: PricingService

        def __init__(self) -> None:
            self.pricing = PricingService()

    async with Module(Catalog, Settings(increment=7)) as catalog:

        @action
        async def prepare_quote(settings: Settings = Depends()) -> None:
            assert settings.increment == 11
            assert await catalog.pricing.price() == 7
            if failure is not None:
                raise failure

        class Consumer(Facade):
            quote: Callable[[], Awaitable[None]] = prepare_quote

        with pytest.raises(
            FastSproutError, match="require an async invocation"
        ):
            _ = catalog.pricing.value

        async with Module(Consumer, Settings(increment=11)) as consumer:
            expectation = (
                pytest.raises(FastSproutError, match="quote failed")
                if failure is not None
                else nullcontext()
            )
            with expectation:
                await consumer.quote()

        assert seen == [(7, failure)]


def test_sync_injector_rejects_an_async_yield_provider() -> None:
    async def provide() -> AsyncIterator[int]:
        yield 7

    with pytest.raises(FastSproutError, match="Async dependency needs async"):
        DependencyInjector().resolve(Depends(provide), int)
