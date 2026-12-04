"""Regression tests for module discovery and diagnostics."""

from importlib import import_module
from pathlib import Path

import pytest
from pydantic_settings import BaseSettings

from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.modular import Facadeable, Module, Moduleable


@pytest.mark.asyncio
async def test_inline_module_ignores_broken_unrelated_entry(
    installed_modules: Path,
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    info.write_text(
        info.read_text().replace("example_a:Public", "missing_module:Public")
    )

    class Inline:
        @classmethod
        def __help__(cls) -> str:
            return "Inline"

    # when
    await Boot(AdapterWithoutFacadeLookup(Module(Inline))).run()


@pytest.mark.asyncio
async def test_inline_module_ignores_unrelated_ambiguous_distribution(
    installed_modules: Path,
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    info.write_text(
        info.read_text().replace(
            "[fastsprout.implementations]",
            "other = example_a:Public\n[fastsprout.implementations]",
        )
    )

    class Inline:
        @classmethod
        def __help__(cls) -> str:
            return "Inline"

    # when
    await Boot(AdapterWithoutFacadeLookup(Module(Inline))).run()

    # then
    assert import_module("example_a").events == []


@pytest.mark.asyncio
async def test_installed_module_ignores_unrelated_ambiguous_distribution(
    installed_modules: Path,
) -> None:
    # given
    info = installed_modules / "unrelated-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Name: unrelated\nVersion: 1.0\n")
    (info / "entry_points.txt").write_text(
        "[fastsprout.modules]\na = missing_module:First\nb = missing_module:Second\n"
    )
    selected = import_module("example_b").module

    # when
    await Boot(AdapterWithoutFacadeLookup(selected)).run()

    # then
    assert import_module("example_a").events == ["open", "init", "close"]


class AdapterWithoutFacadeLookup:
    def __init__(self, *modules: Moduleable[Facadeable, BaseSettings]) -> None:
        self.modules = modules

    def include(self, *modules: Moduleable[Facadeable, BaseSettings]) -> None:
        self.modules += modules

    async def __call__(self, host: Hostable) -> None:
        assert host.active


@pytest.mark.asyncio
@pytest.mark.parametrize("selected_package", ["a", "b"])
@pytest.mark.parametrize("duplicate_name", ["a", "other"])
async def test_required_ambiguous_distribution_fails_before_activation(
    installed_modules: Path, selected_package: str, duplicate_name: str
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    info.write_text(
        info.read_text().replace(
            "[fastsprout.implementations]",
            f"{duplicate_name} = example_a:Public\n[fastsprout.implementations]",
        )
    )
    selected = import_module(f"example_{selected_package}").module

    # when
    with pytest.raises(
        FastSproutError, match="Multiple module entry points in example-a"
    ):
        await Boot(AdapterWithoutFacadeLookup(selected)).run()

    # then
    assert import_module("example_a").events == []


@pytest.mark.asyncio
async def test_required_duplicate_implementations_fail_before_activation(
    installed_modules: Path,
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    info.write_text(info.read_text() + "a = example_a:module\n")
    selected = import_module("example_b").module

    # when
    with pytest.raises(
        FastSproutError, match="Multiple module implementations in example-a"
    ):
        await Boot(AdapterWithoutFacadeLookup(selected)).run()

    # then
    assert import_module("example_a").events == []


@pytest.mark.asyncio
async def test_selected_module_ignores_unused_implementation_entrypoints(
    installed_modules: Path,
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    info.write_text(info.read_text() + "a = example_a:module\n")
    selected = import_module("example_a").module

    # when
    await Boot(AdapterWithoutFacadeLookup(selected)).run()

    # then
    assert import_module("example_a").events == ["open", "init", "close"]


@pytest.mark.asyncio
@pytest.mark.parametrize("selected_package", ["a", "b"])
async def test_ambiguous_distribution_fails_before_activation(
    installed_modules: Path, selected_package: str
) -> None:
    # given
    info = installed_modules / "alias_a-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Name: alias-a\nVersion: 1.0\n")
    (info / "entry_points.txt").write_text(
        "[fastsprout.modules]\na = example_a:Public\n"
    )
    selected = import_module(f"example_{selected_package}").module

    # when
    with pytest.raises(FastSproutError, match="Multiple distributions expose"):
        await Boot(AdapterWithoutFacadeLookup(selected)).run()

    # then
    assert import_module("example_a").events == []


@pytest.mark.asyncio
async def test_provider_error_reports_actual_type(
    installed_modules: Path,
) -> None:
    # given
    facade = import_module("example_a").Public

    def configure(injector: DependencyInjector) -> None:
        injector.dependency_providers[facade] = lambda: 1

    module = Module(facade, configure=configure)

    # when
    with pytest.raises(FastSproutError, match="Public returned int"):
        await Boot(AdapterWithoutFacadeLookup(module)).run()
