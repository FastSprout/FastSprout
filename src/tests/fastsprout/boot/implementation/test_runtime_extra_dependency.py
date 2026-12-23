"""Module dependencies declared through installation extras."""

import sys
from collections.abc import Sequence
from pathlib import Path

import pytest
from pydantic_settings import BaseSettings

from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import DependencyInjector, FastSproutError
from fastsprout.modular import Facadeable, Moduleable

from .conftest import load_installed_module
from .test_runtime import Adapter as QuoteAdapter

type Declaration = Moduleable[Facadeable, BaseSettings]


@pytest.mark.parametrize("selection", ["none", "dependency", "self", "unknown"])
async def test_dependency_explicitly_requests_an_extra(
    installed_modules: Path,
    monkeypatch: pytest.MonkeyPatch,
    selection: str,
) -> None:
    # given
    upstream = installed_modules / "example_a-1.0.dist-info" / "METADATA"
    upstream.write_text(
        upstream.read_text()
        + "Provides-Extra: runtime\n"
        + 'Requires-Dist: optional-module; extra == "runtime"\n'
        + (
            "Requires-Dist: example-a[runtime]>=1\n"
            if selection == "self"
            else ""
        )
    )
    consumer = installed_modules / "example_b-1.0.dist-info" / "METADATA"
    if selection in {"dependency", "unknown"}:
        extra = "runtime" if selection == "dependency" else "unknown"
        consumer.write_text(
            consumer.read_text() + f"Requires-Dist: example-a[{extra}]>=1\n"
        )
    optional = installed_modules / "optional_module-1.0.dist-info"
    optional.mkdir()
    (optional / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: optional-module\nVersion: 1.0\n"
    )
    (optional / "entry_points.txt").write_text(
        "[fastsprout.modules]\noptional = optional_module:Public\n"
        "[fastsprout.implementations]\noptional = optional_module:module\n"
    )
    (installed_modules / "optional_module.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "from example_a import events\n"
        "class Public(Facade):\n"
        "    def __init__(self): events.append('optional')\n"
        "module = Module(Public)\n"
    )
    monkeypatch.delitem(sys.modules, "optional_module", raising=False)
    first = load_installed_module("example_a")
    adapter = QuoteAdapter(
        first.module, load_installed_module("example_b").module
    )
    selected = adapter.modules

    # when
    await Boot(adapter).run()

    # then
    assert adapter.modules == selected
    assert adapter.values == ["AB"]
    expected = (
        ["optional", "open", "init", "close"]
        if selection in {"dependency", "self"}
        else ["open", "init", "close"]
    )
    assert first.events == expected


@pytest.mark.parametrize("base_declared", [False, True])
async def test_runtime_extra_requires_a_base_dependency(
    installed_modules: Path,
    monkeypatch: pytest.MonkeyPatch,
    base_declared: bool,
) -> None:
    # given
    info = installed_modules / "example_b-1.0.dist-info" / "METADATA"
    info.write_text(
        info.read_text().replace(
            "Requires-Dist: example-a>=1\n",
            "Provides-Extra: runtime\n"
            + ("Requires-Dist: example-a>=1\n" if base_declared else "")
            + 'Requires-Dist: example-a>=1; extra == "runtime"\n',
        )
    )
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")

    def configure(injector: DependencyInjector) -> None:
        first.events.append("configured")

    monkeypatch.setattr(first.module, "configure", configure)

    class Adapter:
        modules: Sequence[Declaration] = (second.module,)

        def include(self, *modules: Declaration) -> None:
            self.modules = (*self.modules, *modules)

        async def __call__(self, host: Hostable) -> None:
            assert host.get(second.Public).result == "AB"

    # when
    if base_declared:
        await Boot(Adapter()).run()
    else:
        with pytest.raises(FastSproutError, match="not a declared dependency"):
            await Boot(Adapter()).run()

    # then
    assert first.events == (
        ["configured", "open", "init", "close"] if base_declared else []
    )
