"""Regression tests for module discovery and diagnostics."""

import sys
from importlib import import_module, metadata
from itertools import pairwise
from pathlib import Path

import pytest
from pydantic_settings import BaseSettings

from fastsprout.boot.implementation import Boot
from fastsprout.boot.implementation.entry_points import module_entry_points
from fastsprout.boot.protocols import Hostable
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.modular import Facadeable, Module, Moduleable


@pytest.mark.parametrize("damage", ["entry", "name"])
async def test_inline_module_ignores_broken_unrelated_entry(
    installed_modules: Path, damage: str
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info"
    if damage == "entry":
        entry = info / "entry_points.txt"
        entry.write_text(
            entry.read_text().replace(
                "example_a:Public", "missing_module:Public"
            )
        )
    else:
        metadata = info / "METADATA"
        metadata.write_text(
            metadata.read_text().replace("Name: example-a", "Name: wrong")
        )

    class Inline:
        @classmethod
        def __help__(cls) -> str:
            return "Inline"

    # when
    await Boot(AdapterWithoutFacadeLookup(Module(Inline))).run()


async def test_required_module_with_inconsistent_distribution_name_is_not_omitted(
    installed_modules: Path,
) -> None:
    # given
    metadata = installed_modules / "example_a-1.0.dist-info/METADATA"
    metadata.write_text(
        metadata.read_text().replace("Name: example-a", "Name: wrong")
    )
    consumer = installed_modules / "example_b.py"
    consumer.write_text(
        consumer.read_text()
        .replace("dep: A = Depends(), ", "")
        .replace("dep.text + ", "")
    )
    selected = import_module("example_b")

    # when
    with pytest.raises(
        FastSproutError,
        match=r"Distribution name mismatch: expected example-a, got wrong",
    ):
        await Boot(AdapterWithoutFacadeLookup(selected.module)).run()

    # then
    assert import_module("example_a").events == selected.events == []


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
@pytest.mark.parametrize("implementation_entry", [False, True])
async def test_selected_dependency_does_not_load_installed_implementation(
    installed_modules: Path, implementation_entry: bool
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    entry_points = "[fastsprout.modules]\na = example_a:Public\n"
    if implementation_entry:
        entry_points += "[fastsprout.implementations]\na = installed_a:module\n"
        (installed_modules / "installed_a.py").write_text(
            "from example_a import events, module\n"
            "events.append('imported installed implementation')\n"
        )
    info.write_text(entry_points)
    first = import_module("example_a")
    second = import_module("example_b")

    class ConsumerAdapter(AdapterWithoutFacadeLookup):
        async def __call__(self, host: Hostable) -> None:
            assert host.get(second.Public).result == "AB"
            assert host.get(first.Public).text == "A"

    # when
    await Boot(
        AdapterWithoutFacadeLookup(first.module), ConsumerAdapter(second.module)
    ).run()

    # then
    assert first.events == ["open", "init", "close"]
    assert second.events == ["configured"]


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


async def test_cycle_path_follows_dependency_direction(
    installed_modules: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    metadata = installed_modules / "example_a-1.0.dist-info" / "METADATA"
    metadata.write_text(metadata.read_text() + "Requires-Dist: example-c>=1\n")
    for name in ("c", "d"):
        monkeypatch.delitem(sys.modules, f"example_{name}", raising=False)
        (installed_modules / f"example_{name}.py").write_text(
            "from fastsprout.modular import Facade, Module\n"
            "class Public(Facade): pass\n"
            "module = Module(Public)\n"
        )
        info = installed_modules / f"example_{name}-1.0.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(
            f"Name: example-{name}\nVersion: 1.0\nRequires-Dist: example-b>=1\n"
        )
        (info / "entry_points.txt").write_text(
            f"[fastsprout.modules]\n{name} = example_{name}:Public\n"
            f"[fastsprout.implementations]\n{name} = example_{name}:module\n"
        )
    selected = import_module("example_d").module

    # when
    with pytest.raises(
        FastSproutError, match="Cyclic module dependencies"
    ) as error:
        await Boot(AdapterWithoutFacadeLookup(selected)).run()

    # then
    path = str(error.value).removeprefix("Cyclic module dependencies: ")
    facades = path.split(" -> ")
    assert facades[0] == facades[-1]
    assert set(pairwise(facades)) == {
        ("example_a.Public", "example_c.Public"),
        ("example_b.Public", "example_a.Public"),
        ("example_c.Public", "example_b.Public"),
    }
    assert import_module("example_a").events == []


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

    entries, error = module_entry_points(metadata.Distribution.at(info))

    assert error is None
    (entry,) = entries.select(group="fastsprout.modules")
    assert entry.dist is not None
    assert entry.dist.metadata["Name"] == "example-a"
    assert Path(entry.dist.locate_file("example_a.py")) == (
        installed_modules / "example_a.py"
    )
