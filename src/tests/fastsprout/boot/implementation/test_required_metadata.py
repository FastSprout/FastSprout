"""Validate metadata of installed dependencies before module startup."""

import sys
from itertools import pairwise
from pathlib import Path

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.boot.implementation.entry_points import known_module
from fastsprout.core import FastSproutError

from .conftest import load_installed_module
from .test_discovery_regressions import AdapterWithoutFacadeLookup
from .test_distribution_metadata import Adapter as MetadataAdapter
from .test_runtime import Adapter


async def test_missing_required_distribution_fails_before_startup(
    installed_modules: Path,
) -> None:
    info = installed_modules / "example_a-1.0.dist-info"
    info.rename(installed_modules / "uninstalled-example-a")
    selected = load_installed_module("example_b")

    with pytest.raises(
        FastSproutError, match="Missing required distribution example-a"
    ):
        await Boot(Adapter(selected.module)).run()

    assert load_installed_module("example_a").events == selected.events == []


async def test_non_module_package_and_inactive_requirements_do_not_add_modules(
    installed_modules: Path,
) -> None:
    consumer = installed_modules / "example_b-1.0.dist-info" / "METADATA"
    consumer.write_text(
        consumer.read_text()
        + "Requires-Dist: example-utility>=1\n"
        + 'Requires-Dist: example-absent; python_version < "3"\n'
    )
    ordinary = installed_modules / "example_utility-1.0.dist-info"
    ordinary.mkdir()
    (ordinary / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: example-utility\nVersion: 1.0\n"
    )
    selected = load_installed_module("example_b")
    adapter = Adapter(selected.module)

    await Boot(adapter).run()

    assert adapter.values == ["AB"]
    assert adapter.modules == (selected.module,)


@pytest.mark.parametrize(
    ("replacement", "diagnostic"),
    [
        ("", "Missing distribution name for required module example-a"),
        (
            "Name: wrong\n",
            "Distribution name mismatch: expected example-a, got wrong",
        ),
    ],
)
async def test_invalid_required_module_name_fails_before_startup(
    installed_modules: Path, replacement: str, diagnostic: str
) -> None:
    metadata = installed_modules / "example_a-1.0.dist-info/METADATA"
    metadata.write_text(
        metadata.read_text().replace("Name: example-a\n", replacement)
    )
    selected = load_installed_module("example_b")
    with pytest.raises(
        FastSproutError,
        match=diagnostic,
    ):
        await Boot(Adapter(selected.module)).run()

    assert load_installed_module("example_a").events == selected.events == []


def damage_entry_encoding(
    installed_modules: Path, group: str, entry: bytes
) -> None:
    path = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    path.write_bytes(path.read_bytes() + f"\n[{group}]\n".encode() + entry)


async def test_bad_console_encoding_does_not_hide_required_module(
    installed_modules: Path,
) -> None:
    damage_entry_encoding(
        installed_modules, "console_scripts", b"script = example_a:\xff\n"
    )
    adapter = Adapter(load_installed_module("example_b").module)

    await Boot(adapter).run()

    assert adapter.values == ["AB"]


@pytest.mark.parametrize("selected", ["example_a", "example_b"])
async def test_bad_module_encoding_stops_before_activation(
    installed_modules: Path, selected: str
) -> None:
    damage_entry_encoding(
        installed_modules,
        "fastsprout.implementations",
        b"other = example_a:m\xffodule\n",
    )
    with pytest.raises(
        FastSproutError,
        match="Invalid module entry-point metadata in example-a",
    ) as caught:
        await Boot(Adapter(load_installed_module(selected).module)).run()

    assert isinstance(caught.value.__cause__, UnicodeDecodeError)
    assert (
        load_installed_module("example_a").events
        == load_installed_module("example_b").events
        == []
    )


async def test_bad_encoding_in_only_contract_is_not_an_ordinary_dependency(
    installed_modules: Path,
) -> None:
    path = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    path.write_bytes(b"[fastsprout.modules]\na = example_a:Pub\xfflic\n")
    selected = load_installed_module("example_b")
    with pytest.raises(
        FastSproutError,
        match="Invalid module entry-point metadata in example-a",
    ):
        await Boot(Adapter(selected.module)).run()

    assert selected.events == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("field", "message"),
    [
        ("settings", "Module settings must be BaseSettings, got int"),
        ("configure", "Module configure must be callable, got int"),
    ],
)
async def test_invalid_structural_module_configuration_raises_framework_error(
    installed_modules: Path, field: str, message: str
) -> None:
    # given
    source = installed_modules / "example_a.py"
    with source.open("a") as stream:
        stream.write(
            f"bad_module = IndependentModule()\nbad_module.{field} = 1\n"
        )
    info = installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    info.write_text(
        info.read_text().replace("example_a:module", "example_a:bad_module")
    )
    selected = load_installed_module("example_b").module

    # when
    with pytest.raises(FastSproutError, match=message):
        await Boot(Adapter(selected)).run()

    # then
    assert load_installed_module("example_a").events == []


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
    selected = load_installed_module("example_b")

    # when
    with pytest.raises(
        FastSproutError,
        match=r"Distribution name mismatch: expected example-a, got wrong",
    ):
        await Boot(AdapterWithoutFacadeLookup(selected.module)).run()

    # then
    assert load_installed_module("example_a").events == selected.events == []


async def test_missing_name_does_not_make_an_ordinary_package_a_module(
    installed_modules: Path,
) -> None:
    info = installed_modules / "example_utility-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Version: 1.0\n")
    (info / "RECORD").write_bytes(b"\xff")
    consumer = installed_modules / "example_b-1.0.dist-info" / "METADATA"
    consumer.write_text(
        consumer.read_text() + "Requires-Dist: example-utility\n"
    )
    adapter = Adapter(load_installed_module("example_b").module)

    await Boot(adapter).run()

    assert adapter.values == ["AB"]


def test_discovery_can_identify_a_module_without_a_lookup_match() -> None:
    assert known_module("fastsprout-missing-test-distribution", discovered=True)


async def test_unrelated_nameless_module_does_not_hide_dependency_cycle(
    installed_modules: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    monkeypatch.delitem(sys.modules, "example_c", raising=False)
    nameless = installed_modules / "nameless-1.0.dist-info"
    nameless.mkdir()
    (nameless / "METADATA").write_text("Version: 1.0\n")
    (nameless / "entry_points.txt").write_text(
        "[fastsprout.modules]\na = missing_module:Public\n"
    )
    (installed_modules / "example_c.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "class Public(Facade): pass\n"
        "module = Module(Public)\n"
    )
    info = installed_modules / "example_c-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Name: example-c\nVersion: 1.0\nRequires-Dist: example-b>=1\n"
    )
    (info / "entry_points.txt").write_text(
        "[fastsprout.modules]\nc = example_c:Public\n"
        "[fastsprout.implementations]\nc = example_c:module\n"
    )
    metadata = installed_modules / "example_a-1.0.dist-info" / "METADATA"
    metadata.write_text(metadata.read_text() + "Requires-Dist: example-c>=1\n")
    adapter = MetadataAdapter(load_installed_module("example_b").module)

    # when
    with pytest.raises(
        FastSproutError, match="Cyclic module dependencies"
    ) as error:
        await Boot(adapter).run()

    # then
    path = str(error.value).removeprefix("Cyclic module dependencies: ")
    facades = path.split(" -> ")
    assert facades[0] == facades[-1]
    assert set(pairwise(facades)) == {
        ("example_a.Public", "example_c.Public"),
        ("example_b.Public", "example_a.Public"),
        ("example_c.Public", "example_b.Public"),
    }
    assert not adapter.called
    assert load_installed_module("example_a").events == []
