"""Non-FastSprout entry points must not affect the module graph."""

import importlib.metadata
from pathlib import Path

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.boot.implementation.entry_points import module_entry_points
from fastsprout.boot.protocols import Hostable

from .conftest import load_installed_module
from .test_runtime import Adapter


@pytest.mark.parametrize("value", [b"example_a:cli", b"example_a:cl\xff"])
async def test_required_distribution_with_only_console_scripts_is_not_a_module(
    installed_modules: Path, value: bytes
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info"
    entries = info / "entry_points.txt"
    (info / "RECORD").write_text(f"{info.name}/{entries.name},,\n")
    entries.write_bytes(b"[console_scripts]\na = " + value + b"\n")
    consumer = Adapter(load_installed_module("example_b").module)

    # when
    await Boot(consumer).run()

    # then
    assert consumer.values == ["AB"]


@pytest.mark.parametrize("name", ["a", "b"])
@pytest.mark.parametrize("bad_line", [b"invalid", b"cli = example_a:cl\xff"])
async def test_console_script_damage_preserves_dependencies(
    installed_modules: Path, name: str, bad_line: bytes
) -> None:
    # given
    entries = (
        installed_modules / f"example_{name}-1.0.dist-info/entry_points.txt"
    )
    entries.write_bytes(
        entries.read_bytes() + b"\n[console_scripts]\n" + bad_line + b"\n"
    )
    selected = load_installed_module("example_b").module

    class GraphAdapter(Adapter):
        async def __call__(self, host: Hostable) -> None:
            dependency = load_installed_module("example_a").Public
            assert isinstance(host.get(dependency), dependency)
            await super().__call__(host)

    adapter = GraphAdapter(selected)

    # when
    await Boot(adapter).run()

    # then
    assert adapter.values == ["AB"]
    assert load_installed_module("example_a").events == [
        "open",
        "init",
        "close",
    ]


def test_recovered_entry_preserves_distribution_metadata(
    installed_modules: Path,
) -> None:
    info = installed_modules / "example_a-1.0.dist-info"
    manifest = info / "entry_points.txt"
    manifest.write_bytes(
        manifest.read_bytes() + b"[console_scripts]\ninvalid = \xff\n"
    )

    entries, error = module_entry_points(
        importlib.metadata.Distribution.at(info)
    )

    assert error is None
    (entry,) = entries.select(group="fastsprout.modules")
    assert entry.dist is not None
    assert entry.dist.metadata["Name"] == "example-a"
    assert Path(str(entry.dist.locate_file("example_a.py"))) == (
        installed_modules / "example_a.py"
    )


def test_entry_point_file_disappears_during_fallback(tmp_path: Path) -> None:
    failure = ValueError("entry-point metadata changed")

    class RemovedEntryPoints(importlib.metadata.PathDistribution):
        @property
        def entry_points(self) -> importlib.metadata.EntryPoints:
            raise failure

    entries, error = module_entry_points(RemovedEntryPoints(tmp_path))

    assert not entries
    assert error == ("entry-point", failure)
