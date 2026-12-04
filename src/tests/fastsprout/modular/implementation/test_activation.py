import asyncio
from collections.abc import AsyncIterator
from contextlib import nullcontext

import pytest
from pydantic_settings import BaseSettings

from fastsprout.core import (
    DependencyInjector,
    Depends,
    FastSproutError,
    dataclass,
)
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    name: str


class TestActivation:
    @pytest.mark.parametrize("after_close", [False, True])
    async def test_inactive_module_close_uses_framework_error(
        self, after_close: bool
    ) -> None:
        # given
        module = Module(Facade)
        if after_close:
            async with module:
                pass

        # when
        with pytest.raises(FastSproutError) as error:
            await module.__aexit__(None, None, None)

        # then
        assert isinstance(error.value, RuntimeError)
        assert str(error.value) == "Module is not active in this context"

    @pytest.mark.parametrize("fail", [False, True])
    async def test_resources_close_on_exit_or_failed_startup(
        self, fail: bool
    ) -> None:
        # given
        closed: list[str] = []
        supplied = Settings(name="local")

        async def open_session() -> AsyncIterator[str]:
            try:
                yield "session"
            finally:
                closed.append("session")

        def create(
            settings: Settings = Depends(),
            session: str = Depends(open_session),
        ) -> Facade:
            assert settings is supplied
            assert session == "session"
            if fail:
                raise ValueError("startup failed")
            return Facade()

        def configure(injector: DependencyInjector) -> None:
            injector.dependency_providers[Facade] = create

        module = Module(Facade, supplied, configure=configure)

        # when
        expected = (
            pytest.raises(ValueError, match="startup failed")
            if fail
            else nullcontext()
        )
        with expected:
            async with module:
                assert not closed

        # then
        assert closed == ["session"]

    async def test_nested_and_concurrent_entries_close_independently(
        self,
    ) -> None:
        # given
        module = Module(Facade)

        async def enter() -> Facade:
            async with module as facade:
                await asyncio.sleep(0)
                return facade

        # when
        async with module as outer:
            async with module as inner:
                left, right = await asyncio.gather(enter(), enter())

        # then
        assert len({outer, inner, left, right}) == 4

    async def test_rejects_incompatible_facade(self) -> None:
        # given
        def configure(injector: DependencyInjector) -> None:
            injector.dependency_providers[Facade] = lambda: None

        module = Module(Facade, configure=configure)

        # when
        with pytest.raises(FastSproutError, match="Facade returned NoneType"):
            async with module:
                # then
                pytest.fail("The provider returned an incompatible facade")


@dataclass
class UnhashableSettingsProvider:
    async def __call__(self, settings: Settings = Depends()) -> str:
        return settings.name


async def test_unhashable_registered_provider_uses_module_settings() -> None:
    def contract() -> str:
        raise AssertionError("The configured provider must be used")

    class ConfiguredFacade(Facade):
        def __init__(self, value: str = Depends(contract)) -> None:
            self.value = value

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[contract] = UnhashableSettingsProvider()

    async def run(name: str) -> str:
        module = Module(
            ConfiguredFacade, Settings(name=name), configure=configure
        )
        async with module as facade:
            return facade.value

    assert await asyncio.gather(run("first"), run("second")) == [
        "first",
        "second",
    ]
