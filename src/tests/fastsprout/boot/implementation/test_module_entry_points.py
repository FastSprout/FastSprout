"""Diagnose damaged entry points only when a running graph needs them."""

from importlib import import_module
from pathlib import Path

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.core import FastSproutError
from fastsprout.modular import Facade, Module

from .test_discovery_regressions import AdapterWithoutFacadeLookup


@pytest.mark.parametrize(
    ("group", "required"),
    [("console_scripts", False), ("fastsprout.modules", True)],
)
async def test_malformed_entry_point_lines_are_isolated_by_group(
    installed_modules: Path, group: str, required: bool
) -> None:
    # given
    manifest = (
        installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    )
    manifest.write_text(manifest.read_text() + f"\n[{group}]\ninvalid\n")
    boot = Boot(AdapterWithoutFacadeLookup(import_module("example_b").module))

    # when
    if required:
        with pytest.raises(
            FastSproutError, match="Invalid module entry points in example-a"
        ):
            await boot.run()
    else:
        await boot.run()

    # then
    assert import_module("example_a").events == (
        [] if required else ["open", "init", "close"]
    )


async def test_required_implementation_without_contract_fails_before_activation(
    installed_modules: Path,
) -> None:
    # given
    manifest = (
        installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    )
    manifest.write_text("[fastsprout.implementations]\na = example_a:module\n")
    first = import_module("example_a")
    second = import_module("example_b")
    inline = AdapterWithoutFacadeLookup(Module(Facade))

    # when
    await Boot(inline).run()
    with pytest.raises(
        FastSproutError,
        match="Missing module contract entry point in example-a",
    ):
        await Boot(AdapterWithoutFacadeLookup(second.module)).run()

    # then
    assert first.events == second.events == []


@pytest.mark.parametrize("as_directory", [False, True])
async def test_required_entry_points_record_cannot_be_unreadable(
    installed_modules: Path, as_directory: bool
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info"
    manifest = info / "entry_points.txt"
    (info / "RECORD").write_text(f"{info.name}/{manifest.name},,\n")
    manifest.unlink()
    if as_directory:
        manifest.mkdir()
    second = import_module("example_b")
    inline = AdapterWithoutFacadeLookup(Module(Facade))

    # when
    await Boot(inline).run()
    with pytest.raises(
        FastSproutError,
        match="Unreadable module entry-point metadata in example-a",
    ) as error:
        await Boot(AdapterWithoutFacadeLookup(second.module)).run()

    # then
    assert isinstance(error.value.__cause__, OSError)
    assert import_module("example_a").events == second.events == []
