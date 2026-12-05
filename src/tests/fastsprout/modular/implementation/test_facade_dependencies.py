"""Facade dependencies reuse their module's active facade."""

from collections.abc import AsyncIterator, Callable

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.core import DependencyInjector, Depends
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    value: str = "default"


class Public(Facade):
    @action
    async def read(self, settings: Settings = Depends()) -> tuple[int, str]:
        return id(self), settings.value

    @action
    async def indirect(self) -> tuple[int, str]:
        return await call()


@action
async def call(
    result: tuple[int, str] = Depends(Public.read),
) -> tuple[int, str]:
    return result


@pytest.mark.parametrize(
    "registry", ["dependency_providers", "dependency_overrides"]
)
async def test_class_method_dependency_uses_the_active_facade(
    registry: str,
) -> None:
    # given
    cleanup: list[tuple[int, str]] = []
    configured: list[DependencyInjector] = []
    original_overrides: dict[Callable[..., object], Callable[..., object]] = {}

    constructed: list[Public] = []

    async def create() -> AsyncIterator[Public]:
        facade = Public()
        constructed.append(facade)
        try:
            yield facade
        finally:
            if facade is constructed[0]:
                cleanup.append(await call())

    def configure(injector: DependencyInjector) -> None:
        configured.append(injector)
        getattr(injector, registry)[Public] = create
        original_overrides.update(injector.dependency_overrides)

    module = Module(Public, Settings(value="owned"), configure=configure)

    # when
    async with module as public:
        actual = await public.indirect()

    # then
    assert actual == (id(public), "owned")
    assert cleanup == [actual]
    assert constructed == [public]
    assert configured[0].dependency_overrides == original_overrides
