"""Entry-point imports cannot terminate an unrelated module."""

import asyncio
from pathlib import Path

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.boot.implementation.discovery import ModuleGraph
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


@pytest.mark.parametrize("target", ["invalid entry", "json"])
async def test_unrelated_invalid_contract_target_does_not_stop_inline_module(
    installed_modules: Path, target: str
) -> None:
    # given
    entry = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entry.write_text(f"[fastsprout.modules]\na = {target}\n")
    adapter = AdapterWithoutFacadeLookup(Module(Facade))

    # when
    await Boot(adapter).run()

    # then
    assert load_installed_module("example_a").events == []


@pytest.mark.parametrize("exception", [OSError, SystemExit])
async def test_contract_validation_failure_is_scoped_to_required_modules(
    installed_modules: Path, exception: type[BaseException]
) -> None:
    # given
    source = installed_modules / "example_a.py"
    source.write_text(
        source.read_text() + "\nclass GuardMeta(type):\n"
        "    def __getattribute__(cls, name):\n"
        f"        if name == '__help__': raise {exception.__name__}('broken help')\n"
        "        return super().__getattribute__(name)\n"
        "class Invalid(metaclass=GuardMeta): pass\n"
    )
    entry = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entry.write_text("[fastsprout.modules]\na = example_a:Invalid\n")
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")

    # when
    await Boot(AdapterWithoutFacadeLookup(Module(Facade))).run()
    with pytest.raises(
        FastSproutError, match="Invalid facade entry point: a"
    ) as failure:
        await Boot(AdapterWithoutFacadeLookup(second.module)).run()
    with pytest.raises(
        FastSproutError, match="Cannot inspect facade contract"
    ) as selected_failure:
        await Boot(AdapterWithoutFacadeLookup(Module(first.Invalid))).run()

    # then
    assert isinstance(failure.value.__cause__, exception)
    assert str(failure.value.__cause__) == "broken help"
    assert isinstance(selected_failure.value.__cause__, exception)
    assert str(selected_failure.value.__cause__) == "broken help"
    assert first.events == second.events == []


@pytest.mark.parametrize(
    ("exception", "expression"),
    [
        (KeyboardInterrupt, "KeyboardInterrupt"),
        (asyncio.CancelledError, "asyncio.CancelledError"),
    ],
)
async def test_contract_validation_interrupts_propagate(
    installed_modules: Path, exception: type[BaseException], expression: str
) -> None:
    # given
    source = installed_modules / "example_a.py"
    source.write_text(
        source.read_text() + "\nimport asyncio\nclass GuardMeta(type):\n"
        "    def __getattribute__(cls, name):\n"
        f"        if name == '__help__': raise {expression}()\n"
        "        return super().__getattribute__(name)\n"
        "class Invalid(metaclass=GuardMeta): pass\n"
    )
    entry = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entry.write_text("[fastsprout.modules]\na = example_a:Invalid\n")

    # when
    with pytest.raises(exception) as failure:
        await Boot(AdapterWithoutFacadeLookup(Module(Facade))).run()

    # then
    assert isinstance(failure.value, exception)


@pytest.mark.parametrize(
    ("exception", "expression"),
    [
        (OSError, "OSError"),
        (SystemExit, "SystemExit"),
        (FastSproutError, "FastSproutError"),
        (KeyboardInterrupt, "KeyboardInterrupt"),
        (asyncio.CancelledError, "asyncio.CancelledError"),
    ],
)
@pytest.mark.parametrize(
    "field", ["facade", "settings", "configure", "__help__"]
)
async def test_required_implementation_validation_failure(
    installed_modules: Path,
    exception: type[BaseException],
    expression: str,
    field: str,
) -> None:
    # given
    source = installed_modules / "example_a.py"
    source.write_text(
        source.read_text()
        + "\nimport asyncio\nfrom fastsprout.core import FastSproutError\nclass Broken:\n"
        "    facade = Public\n"
        "    settings = None\n"
        "    configure = None\n"
        "    def __help__(self): return ''\n"
        "    def __getattribute__(self, name):\n"
        f"        if name == '{field}': raise {expression}('broken field')\n"
        "        return super().__getattribute__(name)\n"
        "module = Broken()\n"
    )
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")
    wrapped = exception in (OSError, SystemExit)
    expected = FastSproutError if wrapped else exception

    # when
    with pytest.raises(expected) as failure:
        await Boot(AdapterWithoutFacadeLookup(second.module)).run()

    # then
    if wrapped:
        assert (
            str(failure.value)
            == "Cannot inspect module implementation in example-a"
        )
    error = failure.value.__cause__ if wrapped else failure.value
    assert isinstance(error, exception)
    assert str(error) == "broken field"
    assert first.events == second.events == []


def test_unrelated_contract_failure_does_not_read_selected_class_metadata(
    installed_modules: Path,
) -> None:
    # given
    entry = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entry.write_text("[fastsprout.modules]\na = broken_contract:Public\n")
    (installed_modules / "broken_contract.py").write_text(
        "raise OSError('contract unavailable')\n"
    )

    class Guard(type):
        def __getattribute__(cls, name: str) -> object:
            if name == "__module__":
                raise AssertionError("Class metadata was accessed")
            return super().__getattribute__(name)

    class Inline(Facade, metaclass=Guard):
        pass

    # when
    modules = ModuleGraph((Module(Inline),)).collect()

    # then
    assert len(modules) == 1
    assert modules[0].facade is Inline


@pytest.mark.parametrize("unnamed", [False, True])
@pytest.mark.parametrize("exception", [OSError, SystemExit])
async def test_selected_facade_contract_load_failure_is_not_ignored(
    installed_modules: Path, unnamed: bool, exception: type[BaseException]
) -> None:
    # given
    source = installed_modules / "example_a.py"
    source.write_text(
        source.read_text() + "\nlookups = []\nclass GuardMeta(type):\n"
        "    def __getattribute__(cls, name):\n"
        "        if name == 'Contract':\n"
        "            lookups.append(name)\n"
        f"            raise {exception.__name__}('contract unavailable')\n"
        "        return super().__getattribute__(name)\n"
        "class Guard(metaclass=GuardMeta):\n"
        "    Contract = Public\n"
    )
    info = installed_modules / "example_a-1.0.dist-info"
    (info / "entry_points.txt").write_text(
        "[fastsprout.modules]\na = example_a:Guard.Contract\n"
    )
    if unnamed:
        (info / "METADATA").write_text("Metadata-Version: 2.1\nVersion: 1.0\n")
    selected = load_installed_module("example_a")

    # when
    await Boot(AdapterWithoutFacadeLookup(Module(Facade))).run()
    with pytest.raises(
        FastSproutError, match="Cannot load entry point a"
    ) as failure:
        await Boot(AdapterWithoutFacadeLookup(selected.module)).run()

    # then
    assert isinstance(failure.value.__cause__, exception)
    assert str(failure.value.__cause__) == "contract unavailable"
    assert selected.events == []
    assert selected.lookups == ["Contract", "Contract"]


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
