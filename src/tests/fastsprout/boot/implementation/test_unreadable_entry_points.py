"""Entry-point read failures are isolated to the required distribution."""

import importlib.metadata
from pathlib import Path
from typing import Literal

import pytest

from fastsprout.boot.implementation import Boot
from fastsprout.core import FastSproutError
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module
from .test_discovery_regressions import AdapterWithoutFacadeLookup


@pytest.fixture
def unreadable_entry_points(
    installed_modules: Path,
    monkeypatch: pytest.MonkeyPatch,
    fail_on: int,
    failure: Literal["io", "encoding", "unrelated"],
) -> None:
    (installed_modules / "example_a-1.0.dist-info/RECORD").write_text(
        "example_a.py,,\n"
    )
    original = importlib.metadata.PathDistribution.read_text
    reads = 0

    def read_text(
        distribution: importlib.metadata.PathDistribution, filename: str
    ) -> str | None:
        nonlocal reads
        if (
            filename == "entry_points.txt"
            and distribution.metadata.get("Name") == "example-a"
        ):
            reads += 1
            if fail_on == 0 or reads == fail_on:
                if failure == "io":
                    raise OSError("entry points unavailable")
                text = original(distribution, filename) or ""
                raw = (
                    text.encode() + b"\n[console_scripts]\nitem = \xff\n"
                    if failure == "unrelated"
                    else b"\xff"
                )
                raise UnicodeDecodeError("utf-8", raw, 0, 1, "invalid")
        return original(distribution, filename)

    monkeypatch.setattr(
        importlib.metadata.PathDistribution, "read_text", read_text
    )


@pytest.mark.parametrize(
    ("fail_on", "selected_name"),
    [
        (1, None),
        (1, "example_a"),
        (1, "example_b"),
        (2, None),
        (2, "example_a"),
    ],
)
@pytest.mark.parametrize("failure", ["io", "encoding"])
async def test_entry_point_read_failure(
    unreadable_entry_points: None,
    selected_name: Literal["example_a", "example_b"] | None,
    failure: Literal["io", "encoding"],
) -> None:
    # given
    class Inline(Facade):
        pass

    selected = (
        Module(Inline)
        if selected_name is None
        else load_installed_module(selected_name).module
    )

    # when
    cause: BaseException | None = None
    if selected_name is None:
        await Boot(AdapterWithoutFacadeLookup(selected)).run()
    else:
        with pytest.raises(
            FastSproutError, match="entry-point metadata in example-a"
        ) as caught:
            await Boot(AdapterWithoutFacadeLookup(selected)).run()
        cause = caught.value.__cause__

    # then
    if selected_name is not None:
        assert isinstance(
            cause, OSError if failure == "io" else UnicodeDecodeError
        )
        assert load_installed_module("example_a").events == []


@pytest.mark.parametrize("fail_on", [1, 2])
@pytest.mark.parametrize("failure", ["unrelated"])
async def test_unrelated_encoding_error_keeps_readable_contract(
    unreadable_entry_points: None,
) -> None:
    # given
    module = load_installed_module("example_a")

    # when
    await Boot(AdapterWithoutFacadeLookup(module.module)).run()

    # then
    assert module.events == ["open", "init", "close"]


@pytest.mark.parametrize("fail_on", [1])
@pytest.mark.parametrize("failure", ["io", "encoding"])
async def test_inline_facade_ignores_unrelated_entry_point_error_in_its_package(
    installed_modules: Path,
    unreadable_entry_points: None,
) -> None:
    # given
    entries = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entries.write_text("[console_scripts]\nexample = example_a:module\n")
    module = load_installed_module("example_a")

    # when
    await Boot(AdapterWithoutFacadeLookup(module.module)).run()

    # then
    assert module.events == ["open", "init", "close"]


@pytest.mark.parametrize("fail_on", [1])
@pytest.mark.parametrize("failure", ["io", "encoding"])
async def test_readable_reexport_identifies_selected_facade_after_read_error(
    installed_modules: Path,
    unreadable_entry_points: None,
    failure: Literal["io", "encoding"],
) -> None:
    # given
    (installed_modules / "public_alias.py").write_text(
        "from example_a import Public as API\n"
    )
    entries = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entries.write_text("[fastsprout.modules]\na = public_alias:API\n")
    module = load_installed_module("example_a")
    load_installed_module("public_alias")

    # when
    with pytest.raises(FastSproutError, match="entry-point metadata") as caught:
        await Boot(AdapterWithoutFacadeLookup(module.module)).run()

    # then
    assert isinstance(
        caught.value.__cause__,
        OSError if failure == "io" else UnicodeDecodeError,
    )
    assert module.events == []


@pytest.mark.parametrize("fail_on", [0])
@pytest.mark.parametrize("failure", ["io", "encoding"])
@pytest.mark.parametrize("selected_name", ["example_a", "example_b"])
async def test_permanently_unreadable_entry_points_require_a_dependency(
    installed_modules: Path,
    unreadable_entry_points: None,
    selected_name: Literal["example_a", "example_b"],
    failure: Literal["io", "encoding"],
) -> None:
    # given
    if selected_name == "example_a":
        entries = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
        entries.write_text("[console_scripts]\nexample = example_a:module\n")
    module = load_installed_module(selected_name)

    # when
    if selected_name == "example_b":
        with pytest.raises(
            FastSproutError, match="entry-point metadata"
        ) as caught:
            await Boot(AdapterWithoutFacadeLookup(module.module)).run()
        assert isinstance(
            caught.value.__cause__,
            OSError if failure == "io" else UnicodeDecodeError,
        )
    else:
        await Boot(AdapterWithoutFacadeLookup(module.module)).run()

    # then
    assert load_installed_module("example_a").events == (
        [] if selected_name == "example_b" else ["open", "init", "close"]
    )


@pytest.mark.parametrize("missing_source", [False, True])
async def test_unreadable_file_records_do_not_block_inline_modules(
    installed_modules: Path,
    monkeypatch: pytest.MonkeyPatch,
    missing_source: bool,
) -> None:
    # given
    class Inline(Facade):
        pass

    if missing_source:
        monkeypatch.setattr(Inline, "__module__", "not_loaded")
    original = importlib.metadata.PathDistribution.read_text

    def read_text(
        distribution: importlib.metadata.PathDistribution, filename: str
    ) -> str | None:
        if (
            filename in {"entry_points.txt", "RECORD"}
            and distribution.metadata.get("Name") == "example-a"
        ):
            raise OSError("metadata unavailable")
        return original(distribution, filename)

    monkeypatch.setattr(
        importlib.metadata.PathDistribution, "read_text", read_text
    )
    # when
    await Boot(AdapterWithoutFacadeLookup(Module(Inline))).run()

    # then
    assert load_installed_module("example_a").events == []


@pytest.fixture
def malformed_recovery(
    installed_modules: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: Literal["encoding", "missing"],
) -> None:
    entries = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entries.write_text("[console_scripts]\ninvalid\n")
    original = importlib.metadata.PathDistribution.read_text
    reads = 0

    def read_text(
        distribution: importlib.metadata.PathDistribution, filename: str
    ) -> str | None:
        nonlocal reads
        if (
            filename == "entry_points.txt"
            and distribution.metadata.get("Name") == "example-a"
        ):
            reads += 1
            if reads == 2:
                if failure == "missing":
                    return None
                raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid")
        return original(distribution, filename)

    monkeypatch.setattr(
        importlib.metadata.PathDistribution, "read_text", read_text
    )


@pytest.mark.parametrize("required", [False, True])
@pytest.mark.parametrize("failure", ["encoding", "missing"])
async def test_read_error_during_malformed_entry_point_recovery(
    malformed_recovery: None,
    required: bool,
    failure: Literal["encoding", "missing"],
) -> None:
    # given
    class Inline(Facade):
        pass

    module = (
        load_installed_module("example_b").module
        if required
        else Module(Inline)
    )

    # when
    if required:
        with pytest.raises(
            FastSproutError, match="metadata in example-a"
        ) as caught:
            await Boot(AdapterWithoutFacadeLookup(module)).run()
        # then
        expected = UnicodeDecodeError if failure == "encoding" else TypeError
        assert isinstance(caught.value.__cause__, expected)
        assert load_installed_module("example_a").events == []
    else:
        await Boot(AdapterWithoutFacadeLookup(module)).run()
