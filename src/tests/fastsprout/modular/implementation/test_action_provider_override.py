"""Saved facade actions keep their provider when used as dependencies."""

from collections.abc import Awaitable, Callable
from functools import partial
from inspect import unwrap

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    value: str


@action
async def execute(settings: Settings = Depends()) -> str:
    return settings.value


class Public(Facade):
    run: Callable[[], Awaitable[str]] = execute


async def test_consumer_provider_cannot_replace_a_bound_action() -> None:
    # given
    replacements: list[str] = []

    def replacement() -> str:
        replacements.append("called")
        return "replacement"

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_overrides[unwrap(execute)] = replacement

    async def consume(bound: Callable[[], Awaitable[str]]) -> str:
        @action
        async def read_value(value: str = Depends(bound)) -> str:
            return value

        class Consumer(Facade):
            read: Callable[[], Awaitable[str]] = read_value

        async with Module(Consumer, configure=configure) as consumer:
            return await consumer.read()

    # when
    async with Module(Public, Settings(value="owner")) as facade:
        saved = facade.run
        result = await consume(saved)
    with pytest.raises(FastSproutError, match="Module activation is closed"):
        await consume(saved)

    # then
    assert result == "owner"
    assert not replacements


async def test_constructor_dependency_uses_the_action_owners_settings() -> None:
    # given
    async with Module(Public, Settings(value="owner")) as facade:
        saved = facade.run

        class Consumer(Facade):
            def __init__(
                self,
                value: str = Depends(saved),
                settings: Settings = Depends(),
            ) -> None:
                self.values = (value, settings.value)

        # when
        async with Module(Consumer, Settings(value="consumer")) as consumer:
            values = consumer.values

    # then
    assert values == ("owner", "consumer")


async def test_partial_action_keeps_owner_for_dependencies() -> None:
    resolved: list[str] = []

    def source(settings: Settings = Depends()) -> str:
        resolved.append(settings.value)
        return settings.value

    @action
    async def read_source(
        prefix: str,
        settings: "Settings" = Depends(),
        value: str = Depends(source),
    ) -> str:
        assert settings.value == value
        return prefix + value

    class Source(Facade):
        run: Callable[[str], Awaitable[str]] = read_source

    async def consume(bound: Callable[[], Awaitable[str]]) -> str:
        @action
        async def read_value(value: str = Depends(bound)) -> str:
            return value

        class Consumer(Facade):
            read: Callable[[], Awaitable[str]] = read_value

        async with Module(Consumer, Settings(value="consumer")) as consumer:
            return await consumer.read()

    module = Module(Source, Settings(value="owner"))
    async with module as facade:
        saved = partial(facade.run, "value:")
        result = await consume(saved)

    async with module as restarted:
        assert await consume(partial(restarted.run, "new:")) == "new:owner"
        with pytest.raises(
            FastSproutError, match="Module activation is closed"
        ):
            await consume(saved)

    assert result == "value:owner"
    assert resolved == ["owner", "owner"]
