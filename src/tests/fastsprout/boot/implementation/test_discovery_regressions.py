"""Regression tests for module discovery and diagnostics."""

import importlib.metadata as metadata
from importlib import import_module
from pathlib import Path

import pytest
from pydantic_settings import BaseSettings

from fastsprout.boot.implementation import Boot
from fastsprout.boot.implementation.entry_points import read_entry_points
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


@pytest.mark.parametrize("selected", ["inline", "a", "b"])
async def test_invalid_distribution_encoding_only_blocks_affected_modules(
    installed_modules: Path, selected: str
) -> None:
    path = installed_modules / "example_a-1.0.dist-info" / "METADATA"
    path.write_bytes(path.read_bytes() + b"Summary: invalid \xff\n")
    example_a = import_module("example_a")

    class Inline:
        @classmethod
        def __help__(cls) -> str:
            return "Inline"

    if selected == "inline":
        await Boot(AdapterWithoutFacadeLookup(Module(Inline))).run()
    else:
        module = import_module(f"example_{selected}").module
        with pytest.raises(
            FastSproutError, match="Invalid module metadata"
        ) as error:
            await Boot(AdapterWithoutFacadeLookup(module)).run()
        assert isinstance(error.value.__cause__, UnicodeDecodeError)

    assert example_a.events == []


@pytest.mark.parametrize("name", ["", "Name:   \n"])
async def test_selected_facade_needs_a_distribution_name(
    installed_modules: Path, name: str
) -> None:
    manifest = installed_modules / "example_a-1.0.dist-info" / "METADATA"
    manifest.write_text(manifest.read_text().replace("Name: example-a\n", name))
    selected = import_module("example_a")

    class Inline:
        @classmethod
        def __help__(cls) -> str:
            return "Inline"

    await Boot(AdapterWithoutFacadeLookup(Module(Inline))).run()
    with pytest.raises(FastSproutError, match=r"Public.*missing Name"):
        await Boot(AdapterWithoutFacadeLookup(selected.module)).run()

    assert selected.events == []


async def test_unreadable_metadata_with_broken_contract_does_not_block_boot(
    installed_modules: Path,
) -> None:
    info = installed_modules / "example_a-1.0.dist-info"
    manifest = info / "METADATA"
    manifest.write_bytes(manifest.read_bytes() + b"Summary: invalid \xff\n")
    entries = info / "entry_points.txt"
    entries.write_text(
        entries.read_text().replace("example_a:Public", "missing_module:Public")
    )

    class Inline:
        @classmethod
        def __help__(cls) -> str:
            return "Inline"

    await Boot(AdapterWithoutFacadeLookup(Module(Inline))).run()


def test_recovered_entry_preserves_distribution_metadata(
    installed_modules: Path,
) -> None:
    info = installed_modules / "example_a-1.0.dist-info"
    manifest = info / "entry_points.txt"
    manifest.write_bytes(
        manifest.read_bytes() + b"[console_scripts]\ninvalid = \xff\n"
    )

    entries, error = read_entry_points(metadata.Distribution.at(info))

    assert error is None
    (entry,) = entries.select(group="fastsprout.modules")
    assert entry.dist is not None
    assert entry.dist.metadata["Name"] == "example-a"
    assert Path(entry.dist.locate_file("example_a.py")) == (
        installed_modules / "example_a.py"
    )
