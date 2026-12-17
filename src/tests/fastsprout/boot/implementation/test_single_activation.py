from collections.abc import Sequence
from pathlib import Path

import pytest
from pydantic_settings import BaseSettings

from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import FastSproutError
from fastsprout.modular import Facade, Facadeable, Module, Moduleable

from .conftest import load_installed_module


class Adapter:
    def __init__(self, module: Module[Facade]) -> None:
        self.module = module
        self.selected: tuple[Moduleable[Facadeable, BaseSettings], ...] = (
            module,
        )

    @property
    def modules(self) -> Sequence[Moduleable[Facadeable, BaseSettings]]:
        return self.selected

    def include(self, *modules: Moduleable[Facadeable, BaseSettings]) -> None:
        self.selected += modules

    async def __call__(self, host: Hostable) -> None:
        async with self.module:
            pytest.fail("The module must not open twice")


async def test_boot_cannot_reopen_module_in_active_context() -> None:
    module = Module(Facade)
    async with module:
        with pytest.raises(FastSproutError, match="already active"):
            await Boot(Adapter(module)).run()


async def test_adapter_cannot_reopen_boot_module() -> None:
    module = Module(Facade)
    with pytest.RaisesGroup(
        pytest.RaisesExc(FastSproutError, match="already active")
    ):
        await Boot(Adapter(module)).run()


async def test_boot_cannot_reopen_an_installed_dependency(
    installed_modules: Path,
) -> None:
    # given
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")
    started: list[bool] = []

    class Independent(Facade):
        def __init__(self) -> None:
            started.append(True)

    adapter = Adapter(Module(Independent))
    adapter.include(second.module)

    # when
    async with Module(first.Public):
        with pytest.raises(FastSproutError, match="already active"):
            await Boot(adapter).run()
        assert first.events == ["open", "init"]
        assert second.events == []

    # then
    assert started == []
    assert first.events == ["open", "init", "close"]
