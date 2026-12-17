"""A failed Boot startup does not leave unrelated groups bound."""

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.boot.implementation import Boot, ModuleSelection
from fastsprout.boot.protocols import Hostable
from fastsprout.core import DependencyInjector, Depends, FastSproutError
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    value: int = 0


@action
class GroupService:
    @action
    async def read(self, settings: Settings = Depends()) -> int:
        return settings.value


class Source(Facade):
    group: GroupService

    def __init__(self) -> None:
        self.group = GroupService()


class Adapter(ModuleSelection):
    started = False

    async def __call__(self, host: Hostable) -> None:
        self.started = True


async def test_failed_startup_releases_only_new_group_ownership() -> None:
    # given
    source = Source()
    fresh = GroupService()

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[Source] = lambda: source

    class Broken(Facade):
        first: GroupService = fresh
        second: GroupService = source.group

    class Valid(Facade):
        group: GroupService = fresh

    adapter = Adapter()
    adapter.include(Module(Source, Settings(value=7), configure=configure))
    adapter.include(Module(Broken))

    # when
    with pytest.raises(FastSproutError, match="already owned"):
        await Boot(adapter).run()

    async with Module(Valid, Settings(value=11)) as valid:
        recovered = await valid.group.read()

    # then
    assert not adapter.started
    assert recovered == 11
    with pytest.raises(FastSproutError, match="closed"):
        await source.group.read()
