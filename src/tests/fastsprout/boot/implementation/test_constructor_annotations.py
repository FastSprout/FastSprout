"""Verify installed module facades with typing-only fields."""

from pathlib import Path

from fastsprout.boot.implementation import Boot

from .conftest import load_installed_module
from .test_runtime import Adapter


async def test_boot_accepts_typing_only_facade_fields(
    installed_modules: Path,
) -> None:
    for name in ("example_a", "example_b"):
        source = installed_modules / f"{name}.py"
        source.write_text(
            "from __future__ import annotations\n"
            + source.read_text().replace(
                "class Public(Facade):\n",
                "class Public(Facade):\n    public_contract: TypeCheckingOnly\n",
            )
        )
    selected = load_installed_module("example_b").module
    adapter = Adapter(selected)

    await Boot(adapter).run()

    assert adapter.values == ["AB"]
    assert adapter.settings[0] is selected.settings
