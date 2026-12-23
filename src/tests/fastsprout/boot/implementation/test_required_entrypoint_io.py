"""Report entry-point I/O failures in required ordinary packages."""

import importlib.metadata
from pathlib import Path

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.core import FastSproutError

from .conftest import load_installed_module
from .test_distribution_metadata import Adapter


@pytest.mark.parametrize("attempt", [3, 4])
async def test_required_package_entrypoint_read_failure(
    installed_modules: Path, monkeypatch: pytest.MonkeyPatch, attempt: int
) -> None:
    # given
    b_metadata = installed_modules / "example_b-1.0.dist-info/METADATA"
    b_metadata.write_text(
        b_metadata.read_text() + "Requires-Dist: example-utility\n"
    )
    info = installed_modules / "example_utility-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: example-utility\nVersion: 1.0\n"
    )
    (info / "entry_points.txt").write_text(
        "[console_scripts]\nitem = utility:main\n"
    )
    original = importlib.metadata.PathDistribution.read_text
    reads = 0

    def read_text(
        distribution: importlib.metadata.PathDistribution, filename: str
    ) -> str | None:
        nonlocal reads
        if filename == "entry_points.txt":
            metadata = original(distribution, "METADATA") or ""
            if "Name: example-utility\n" in metadata:
                reads += 1
                if reads == attempt:
                    raise OSError("entry points unavailable")
        return original(distribution, filename)

    monkeypatch.setattr(
        importlib.metadata.PathDistribution, "read_text", read_text
    )
    consumer = load_installed_module("example_b")
    adapter = Adapter(consumer.module)

    # when
    with pytest.raises(
        FastSproutError,
        match="Invalid module entry-point metadata in example-utility",
    ) as caught:
        await Boot(adapter).run()

    # then
    assert isinstance(caught.value.__cause__, OSError)
    assert not adapter.called
    assert consumer.events == []
    assert load_installed_module("example_a").events == []
