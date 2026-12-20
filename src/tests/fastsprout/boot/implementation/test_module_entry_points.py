"""Diagnose damaged entry points only when a running graph needs them."""

import sys
from pathlib import Path

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.core import FastSproutError
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Facade, Module
from fastsprout.testing.interfaces import TestRest

from .conftest import load_installed_module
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
    boot = Boot(
        AdapterWithoutFacadeLookup(load_installed_module("example_b").module)
    )

    # when
    if required:
        with pytest.raises(
            FastSproutError,
            match="Invalid module contract metadata in example-a",
        ):
            await boot.run()
    else:
        await boot.run()

    # then
    assert load_installed_module("example_a").events == (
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
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")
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


@pytest.mark.parametrize(
    "group", ["fastsprout.modules", "fastsprout.implementations"]
)
async def test_unclosed_required_entry_point_header_fails_before_activation(
    installed_modules: Path, group: str
) -> None:
    # given
    manifest = (
        installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    )
    manifest.write_text(
        f"[{group} # missing closing bracket\na = example_a:Public\n"
    )
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")

    # when
    await Boot(AdapterWithoutFacadeLookup(Module(Facade))).run()
    with pytest.raises(
        FastSproutError, match="Invalid module entry-point metadata"
    ):
        await Boot(AdapterWithoutFacadeLookup(second.module)).run()

    # then
    assert first.events == second.events == []


@pytest.mark.parametrize("suffix", [" # missing closing bracket", "] trailing"])
@pytest.mark.parametrize("valid_first", [False, True])
@pytest.mark.parametrize("extras", ["", " [optional]"])
async def test_selected_facade_with_a_damaged_contract_header_fails(
    installed_modules: Path, suffix: str, valid_first: bool, extras: str
) -> None:
    manifest = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    manifest.write_text(
        (
            "[fastsprout.modules]\nunknown = missing:Facade\n"
            if valid_first
            else ""
        )
        + f"[fastsprout.modules{suffix}\na = example_a:Public{extras}\n"
    )
    selected = load_installed_module("example_a")

    await Boot(AdapterWithoutFacadeLookup(Module(Facade))).run()
    with pytest.raises(
        FastSproutError, match="Invalid module contract metadata in example-a"
    ):
        await Boot(AdapterWithoutFacadeLookup(selected.module)).run()

    assert selected.events == []


async def test_damaged_unrelated_contract_does_not_import_its_target(
    installed_modules: Path,
) -> None:
    manifest = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    manifest.write_text(
        "[fastsprout.modules] trailing\na = poison_module:Public\n"
        "invalid = not a valid entry\n"
    )
    (installed_modules / "poison_module.py").write_text(
        "raise RuntimeError('must not import')\n"
    )

    await Boot(AdapterWithoutFacadeLookup(Module(Facade))).run()

    assert "poison_module" not in sys.modules


async def test_rest_rejects_a_selected_facade_with_a_damaged_header(
    installed_modules: Path,
) -> None:
    manifest = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    manifest.write_text("[fastsprout.modules] trailing\na = example_a:Public\n")
    selected = load_installed_module("example_a")
    api = Rest()
    api.include(selected.module)

    with pytest.raises(
        FastSproutError, match="Invalid module contract metadata"
    ):
        async with TestRest(api.asgi(Boot(api))):
            pytest.fail("A module with damaged metadata was activated")
    assert selected.events == []


async def test_damaged_selected_contract_with_no_distribution_name_fails(
    installed_modules: Path,
) -> None:
    info = installed_modules / "example_a-1.0.dist-info"
    (info / "entry_points.txt").write_text(
        "[fastsprout.modules] trailing\na = example_a:Public\n"
    )
    (info / "METADATA").write_text("Metadata-Version: 2.1\nVersion: 1.0\n")
    selected = load_installed_module("example_a")

    with pytest.raises(
        FastSproutError,
        match="Cannot identify distribution for selected module",
    ):
        await Boot(AdapterWithoutFacadeLookup(selected.module)).run()
    assert selected.events == []


async def test_similar_unrelated_entry_point_group_is_not_a_module(
    installed_modules: Path,
) -> None:
    # given
    manifest = (
        installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    )
    manifest.write_text("[fastsprout.modules-extra]\na = example_a:Public\n")
    second = load_installed_module("example_b")

    # when
    await Boot(AdapterWithoutFacadeLookup(second.module)).run()

    # then
    assert second.events == ["configured"]


@pytest.mark.parametrize(
    ("group", "kind"),
    [("modules", "contract"), ("implementations", "implementation")],
)
@pytest.mark.parametrize("suffix", [" # missing closing bracket", "] trailing"])
async def test_invalid_header_with_valid_contract_fails(
    installed_modules: Path, group: str, kind: str, suffix: str
) -> None:
    # given
    manifest = (
        installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
    )
    manifest.write_text(
        "[fastsprout.modules]\na = example_a:Public\n"
        f"[fastsprout.{group}{suffix}\n"
        "a = example_a:module\n"
    )
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")

    # when
    with pytest.raises(
        FastSproutError, match=f"Invalid module {kind} metadata"
    ):
        await Boot(AdapterWithoutFacadeLookup(second.module)).run()

    # then
    assert first.events == second.events == []
