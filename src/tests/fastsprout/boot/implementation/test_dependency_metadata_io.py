"""Report dependency metadata failures before activating modules."""

import importlib.metadata
from pathlib import Path
from typing import Literal

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.core import FastSproutError

from .conftest import load_installed_module
from .test_distribution_metadata import Adapter


@pytest.mark.parametrize(
    ("name", "attempt", "kind"), [("b", 2, "dependency"), ("a", 4, "extras")]
)
@pytest.mark.parametrize("encoding", [False, True])
async def test_dependency_metadata_failure_before_startup(
    installed_modules: Path,
    monkeypatch: pytest.MonkeyPatch,
    name: Literal["a", "b"],
    attempt: int,
    kind: str,
    encoding: bool,
) -> None:
    # given
    b_metadata = installed_modules / "example_b-1.0.dist-info/METADATA"
    b_metadata.write_text(
        b_metadata.read_text().replace("example-a>=1", "example-a[feature]>=1")
    )
    original = importlib.metadata.PathDistribution.read_text
    reads = 0

    def read_text(
        distribution: importlib.metadata.PathDistribution, filename: str
    ) -> str | None:
        nonlocal reads
        text = original(distribution, filename)
        if (
            filename == "METADATA"
            and text
            and f"Name: example-{name}\n" in text
        ):
            reads += 1
            if reads == attempt:
                if encoding:
                    raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid")
                raise OSError("metadata unavailable")
        return text

    monkeypatch.setattr(
        importlib.metadata.PathDistribution, "read_text", read_text
    )
    adapter = Adapter(load_installed_module("example_b").module)

    # when
    with pytest.raises(
        FastSproutError, match=f"Cannot read {kind} metadata for example-{name}"
    ) as caught:
        await Boot(adapter).run()

    # then
    assert isinstance(
        caught.value.__cause__, UnicodeDecodeError if encoding else OSError
    )
    assert not adapter.called
    assert load_installed_module("example_a").events == []
    assert load_installed_module("example_b").events == []
