"""Non-FastSprout entry points must not affect the module graph."""

from importlib import import_module
from pathlib import Path

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable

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
    consumer = Adapter(import_module("example_b").module)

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
    selected = import_module("example_b").module

    class GraphAdapter(Adapter):
        async def __call__(self, host: Hostable) -> None:
            dependency = import_module("example_a").Public
            assert isinstance(host.get(dependency), dependency)
            await super().__call__(host)

    adapter = GraphAdapter(selected)

    # when
    await Boot(adapter).run()

    # then
    assert adapter.values == ["AB"]
    assert import_module("example_a").events == ["open", "init", "close"]
