"""Module graphs retain installed distribution metadata."""

from importlib.metadata import Distribution
from pathlib import Path, PurePosixPath

import pytest

from fastsprout.boot.implementation.discovery import ModuleGraph
from fastsprout.boot.implementation.source_boundaries import source_boundaries
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module


def test_unavailable_source_location_does_not_break_graph_ownership(
    installed_modules: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    distribution = Distribution.at(
        installed_modules / "example_a-1.0.dist-info"
    )

    locate = distribution.locate_file
    calls = 0

    def unavailable(path: PurePosixPath) -> Path:
        nonlocal calls
        if str(path) == "example_a.py":
            calls += 1
            if calls > 1:
                raise OSError("source location unavailable")
        return Path(str(locate(path)))

    monkeypatch.setattr(distribution, "locate_file", unavailable)

    # when
    boundaries = source_boundaries({"example-a": distribution})

    # then
    assert boundaries.owners["example_a"] == {"example-a"}
    assert not boundaries.paths


def test_installed_module_distribution(installed_modules: Path) -> None:
    # given
    module = load_installed_module("example_b").module
    graph = ModuleGraph((module,))

    # when
    distribution = graph.distribution(module.facade)

    # then
    assert distribution is not None
    assert distribution.metadata["Name"] == "example-b"
    assert distribution.version == "1.0"


def test_inline_module_has_no_distribution() -> None:
    # given
    class Local(Facade):
        pass

    graph = ModuleGraph((Module(Local),))

    # when
    distribution = graph.distribution(Local)

    # then
    assert distribution is None
