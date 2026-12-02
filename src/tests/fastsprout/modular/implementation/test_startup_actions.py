"""Module configuration remains available to native actions during startup."""

import asyncio

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.boot import Hostable
from fastsprout.boot.implementation import Boot
from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.core.depends import DependsClass, inject_depends
from fastsprout.modular import Facade, Facadeable, Module, Moduleable


class Settings(BaseSettings):
    value: str = "default"


@action
class StartupGroup:
    __slots__ = ()

    async def read(self, settings: Settings = Depends()) -> str:
        await asyncio.sleep(0)
        return settings.value


class Public(Facade):
    def __init__(self, value: str, independent: str, adapter: str) -> None:
        self.value = value
        self.independent = independent
        self.adapter = adapter


class DeferredPublic(Facade):
    def __init__(
        self, active: asyncio.Task[str], late: asyncio.Task[str]
    ) -> None:
        self.active = active
        self.late = late


class Adapter:
    def __init__(self) -> None:
        self.modules: tuple[Moduleable[Facadeable, BaseSettings], ...] = ()
        self.value = ""

    def include(self, *modules: Moduleable[Facadeable, BaseSettings]) -> None:
        self.modules += modules

    async def __call__(self, host: Hostable) -> None:
        self.value = await StartupGroup().read()


async def create_public() -> Public:
    adapter = Adapter()
    await Boot(adapter).run()
    value = await StartupGroup().read()
    independent = DependencyInjector()
    independent.dependency_providers[Settings] = lambda: Settings(value="own")
    settings = independent.resolve(DependsClass(Settings), Settings)
    assert isinstance(settings, Settings)
    return Public(value, settings.value, adapter.value)


def configure(injector: DependencyInjector) -> None:
    injector.dependency_providers[Public] = create_public


async def activate(value: str) -> Public:
    async with Module(
        Public, Settings(value=value), configure=configure
    ) as public:
        return public


class TestStartupActions:
    async def test_parallel_modules_use_their_own_settings(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        values = ("first", "second")
        monkeypatch.setitem(
            inject_depends.dependency_providers,
            Settings,
            lambda: Settings(value="global"),
        )

        # when
        first, second = await asyncio.gather(
            *(activate(value) for value in values)
        )

        # then
        assert (first.value, second.value) == values
        assert first.independent == second.independent == "own"
        assert first.adapter == second.adapter == "global"
        assert await StartupGroup().read() == "global"

    async def test_started_tasks_use_providers_only_while_module_is_open(
        self,
    ) -> None:
        # given
        active, late = asyncio.Event(), asyncio.Event()

        async def read_after(event: asyncio.Event) -> str:
            await event.wait()
            return await StartupGroup().read()

        async def create() -> DeferredPublic:
            return DeferredPublic(
                asyncio.create_task(read_after(active)),
                asyncio.create_task(read_after(late)),
            )

        def bind(injector: DependencyInjector) -> None:
            injector.dependency_providers[DeferredPublic] = create

        # when
        async with Module(
            DeferredPublic, Settings(value="running"), configure=bind
        ) as public:
            active.set()
            result = await public.active
        late.set()
        with pytest.raises(FastSproutError) as error:
            await public.late

        # then
        assert result == "running"
        assert str(error.value) == "Module activation is closed"

    async def test_failed_startup_invalidates_child_scope(self) -> None:
        # given
        release = asyncio.Event()
        task: asyncio.Task[str] | None = None

        async def read_after() -> str:
            await release.wait()
            return await StartupGroup().read()

        async def create() -> DeferredPublic:
            nonlocal task
            task = asyncio.create_task(read_after())
            raise FastSproutError("Startup failed")

        def bind(injector: DependencyInjector) -> None:
            injector.dependency_providers[DeferredPublic] = create

        # when
        with pytest.raises(FastSproutError, match="Startup failed"):
            async with Module(DeferredPublic, Settings(), configure=bind):
                pass
        release.set()

        # then
        assert task is not None
        with pytest.raises(
            FastSproutError, match="Module activation is closed"
        ):
            await task
