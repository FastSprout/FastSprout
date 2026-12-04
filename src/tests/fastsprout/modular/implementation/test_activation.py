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

    async def test_repeated_entry_in_one_context_is_rejected(self) -> None:
        created: list[str] = []

        class Public(Facade):
            def __init__(self) -> None:
                created.append("created")

        module = Module(Public)

        async with module as first:
            with pytest.raises(
                FastSproutError, match="Public is already active"
            ):
                async with module:
                    pytest.fail("The module must not open twice")
            with pytest.raises(FastSproutError, match="already active"):
                async with Module(Public):
                    pytest.fail("The same facade must not open twice")
            assert created == ["created"]
        async with module as second:
            assert first is not second
        assert created == ["created", "created"]

    async def test_rejected_declaration_does_not_change_module_settings(
        self,
    ) -> None:
        configured: list[DependencyInjector] = []

        class Public(Facade):
            def __init__(self, settings: Settings = Depends()) -> None:
                self.settings = settings

        def configure(injector: DependencyInjector) -> None:
            configured.append(injector)

        first = Module(Public, Settings(name="first"))
        second = Module(Public, Settings(name="second"), configure=configure)

        async with first as current:
            with pytest.raises(FastSproutError, match="already active"):
                async with second:
                    pytest.fail("The module must not open twice")
            assert current.settings.name == "first"
            assert configured == []

        async with second as current:
            assert current.settings.name == "second"
        assert len(configured) == 1

    async def test_concurrent_independent_entries(self) -> None:
        module = Module(Facade)

        async def enter() -> Facade:
            async with module as facade:
                await asyncio.sleep(0)
                return facade

        left, right = await asyncio.gather(enter(), enter())
        assert left is not right

    async def test_reentry_during_startup_is_rejected(self) -> None:
        async def create() -> Facade:
            async with module:
                pytest.fail("The module must not open twice")
            return Facade()

        def configure(injector: DependencyInjector) -> None:
            injector.dependency_providers[Facade] = create

        module = Module(Facade, configure=configure)
        for _ in range(2):
            with pytest.raises(FastSproutError, match="already active"):
                async with module:
                    pytest.fail("Startup must fail")

    async def test_child_context_can_open_after_parent_closes(self) -> None:
        module = Module(Facade)
        ready = asyncio.Event()

        async def enter_after_close() -> Facade:
            await ready.wait()
            async with module as facade:
                return facade

        async with module:
            task = asyncio.create_task(enter_after_close())
        ready.set()
        assert isinstance(await task, Facade)

    async def test_child_context_cannot_close_a_finished_activation(
        self,
    ) -> None:
        closed: list[str] = []
        ready = asyncio.Event()

        async def resource() -> AsyncIterator[str]:
            try:
                yield "resource"
            finally:
                closed.append("closed")

        class Public(Facade):
            def __init__(self, value: str = Depends(resource)) -> None:
                self.value = value

        module = Module(Public)

        async def close_after_parent() -> None:
            await ready.wait()
            await module.__aexit__(None, None, None)

        async with module:
            task = asyncio.create_task(close_after_parent())
        ready.set()
        with pytest.raises(FastSproutError, match="not active"):
            await task
        assert closed == ["closed"]

    async def test_child_context_cannot_reopen_active_module(self) -> None:
        module = Module(Facade)

        async def enter() -> None:
            async with module:
                pytest.fail("The module must not open twice")

        async with module:
            with pytest.raises(FastSproutError, match="already active"):
                await asyncio.create_task(enter())

    async def test_reentry_during_cleanup_is_rejected(self) -> None:
        checks: list[str] = []

        async def resource() -> AsyncIterator[str]:
            yield "resource"
            with pytest.raises(FastSproutError, match="already active"):
                async with module:
                    pytest.fail("The module must not open twice")
            checks.append("closed")

        class Public(Facade):
            def __init__(self, value: str = Depends(resource)) -> None:
                self.value = value

        module = Module(Public)
        async with module:
            pass
        assert checks == ["closed"]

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
