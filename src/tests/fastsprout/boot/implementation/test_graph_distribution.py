"""Module graphs retain installed distribution metadata."""

from importlib import import_module
from pathlib import Path

from fastsprout.boot.implementation.discovery import ModuleGraph
from fastsprout.modular import Facade, Module


def test_installed_module_distribution(installed_modules: Path) -> None:
    # given
    module = import_module("example_b").module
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
