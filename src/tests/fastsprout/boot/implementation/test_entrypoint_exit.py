"""Entry-point imports cannot terminate an unrelated module."""

import asyncio
from pathlib import Path

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.core import FastSproutError
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module
from .test_discovery_regressions import AdapterWithoutFacadeLookup


async def test_unrelated_contract_exit_does_not_stop_inline_module(
    installed_modules: Path,
) -> None:
    # given
    entry = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entry.write_text("[fastsprout.modules]\na = broken_contract:Public\n")
    (installed_modules / "broken_contract.py").write_text(
        "raise SystemExit(42)\n"
    )

    # when
    await Boot(AdapterWithoutFacadeLookup(Module(Facade))).run()

    # then
    assert load_installed_module("example_a").events == []


@pytest.mark.parametrize("kind", ["contract", "implementation"])
async def test_required_entry_exit_is_reported_before_activation(
    installed_modules: Path,
    kind: str,
) -> None:
    # given
    entry = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entry.write_text(
        "[fastsprout.modules]\n"
        f"a = {'broken_entry' if kind == 'contract' else 'example_a'}:Public\n"
        "[fastsprout.implementations]\n"
        f"a = {'broken_entry' if kind == 'implementation' else 'example_a'}:module\n"
    )
    (installed_modules / "broken_entry.py").write_text("raise SystemExit(42)\n")
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")

    # when
    with pytest.raises(
        FastSproutError, match="Cannot load entry point a"
    ) as failure:
        await Boot(AdapterWithoutFacadeLookup(second.module)).run()

    # then
    assert isinstance(failure.value.__cause__, SystemExit)
    assert failure.value.__cause__.code == 42
    assert first.events == second.events == []


@pytest.mark.parametrize(
    "exception", [KeyboardInterrupt, asyncio.CancelledError]
)
async def test_entry_point_interrupts_propagate(
    installed_modules: Path, exception: type[BaseException]
) -> None:
    # given
    entry = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entry.write_text("[fastsprout.modules]\na = interrupted:Public\n")
    (installed_modules / "interrupted.py").write_text(
        "import asyncio\n"
        + (
            "raise KeyboardInterrupt()\n"
            if exception is KeyboardInterrupt
            else "raise asyncio.CancelledError()\n"
        )
    )

    # when
    with pytest.raises(exception) as failure:
        await Boot(AdapterWithoutFacadeLookup(Module(Facade))).run()

    # then
    assert isinstance(failure.value, exception)
