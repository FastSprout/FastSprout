"""Entry-point read failures are isolated to the required distribution."""

import importlib.metadata
from pathlib import Path

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.core import FastSproutError
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module
from .test_discovery_regressions import AdapterWithoutFacadeLookup


@pytest.mark.parametrize("required", [False, True])
async def test_entry_point_read_failure(
    installed_modules: Path, monkeypatch: pytest.MonkeyPatch, required: bool
) -> None:
    # given
    class Inline(Facade):
        pass

    selected = (
        load_installed_module("example_b").module
        if required
        else Module(Inline)
    )
    original = importlib.metadata.PathDistribution.read_text

    def read_text(
        distribution: importlib.metadata.PathDistribution, filename: str
    ) -> str | None:
        if (
            filename == "entry_points.txt"
            and distribution.metadata.get("Name") == "example-a"
        ):
            raise OSError("entry points unavailable")
        return original(distribution, filename)

    monkeypatch.setattr(
        importlib.metadata.PathDistribution, "read_text", read_text
    )

    # when
    cause: BaseException | None = None
    if required:
        with pytest.raises(
            FastSproutError, match="entry-point metadata in example-a"
        ) as caught:
            await Boot(AdapterWithoutFacadeLookup(selected)).run()
        cause = caught.value.__cause__
    else:
        await Boot(AdapterWithoutFacadeLookup(selected)).run()

    # then
    if required:
        assert isinstance(cause, OSError)
        assert load_installed_module("example_a").events == []
