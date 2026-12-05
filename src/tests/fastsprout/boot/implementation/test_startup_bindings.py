"""Starting a module must not inject the caller's action arguments."""

import pytest
from pydantic_settings import BaseSettings

from fastsprout.actions import action
from fastsprout.boot import Boot, Hostable
from fastsprout.core import Depends
from fastsprout.core.depends import DependsClass, inject_depends
from fastsprout.modular import Facade, Facadeable, Module, Moduleable


def startup_label(label: str = "startup") -> str:
    return label


class Catalog(Facade):
    def __init__(self, value: str = Depends(startup_label)) -> None:
        self.value = value


class Adapter:
    def __init__(self) -> None:
        self.modules: tuple[Moduleable[Facadeable, BaseSettings], ...] = (
            Module(Catalog),
        )
        self.value = ""

    def include(self, *modules: Moduleable[Facadeable, BaseSettings]) -> None:
        self.modules += modules

    async def __call__(self, host: Hostable) -> None:
        self.value = host.get(Catalog).value


@pytest.mark.parametrize("boot", [False, True])
async def test_nested_startup_ignores_caller_arguments(boot: bool) -> None:
    @action
    async def run(label: str) -> str:
        if boot:
            adapter = Adapter()
            await Boot(adapter).run()
            value = adapter.value
        else:
            async with Module(Catalog) as facade:
                value = facade.value

        actual = await inject_depends.aresolve(DependsClass(startup_label), str)
        assert actual == label
        return value

    assert await run("caller") == "startup"
