"""Discovery must not lose modules when entry-point metadata is malformed."""

from pathlib import Path

import pytest

from fastsprout.boot.constants import IMPLEMENTATION_ENTRY_POINT
from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import FastSproutError
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module
from .test_runtime import Adapter


class InlineAdapter(Adapter):
    called = False

    async def __call__(self, host: Hostable) -> None:
        self.called = host.get(Facade) is not None


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ("a = example_a:module", "Missing module contract entry point"),
        ("invalid", "Invalid module implementation metadata"),
    ],
)
async def test_required_implementation_without_a_contract_is_not_omitted(
    installed_modules: Path, entry: str, message: str
) -> None:
    entries = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entries.write_text(f"[{IMPLEMENTATION_ENTRY_POINT}]\n{entry}\n")
    first = load_installed_module("example_a")
    second = load_installed_module("example_b")

    inline = InlineAdapter(Module(Facade))
    await Boot(inline).run()
    with pytest.raises(FastSproutError, match=f"{message} in example-a"):
        await Boot(Adapter(second.module)).run()

    assert inline.called
    assert first.events == second.events == []


@pytest.mark.parametrize("directory", [False, True])
async def test_unavailable_recorded_entry_points_block_only_required_packages(
    installed_modules: Path, directory: bool
) -> None:
    # given
    info = installed_modules / "example_a-1.0.dist-info"
    entries = info / "entry_points.txt"
    (info / "RECORD").write_text(f"{info.name}/{entries.name},,\n")
    entries.unlink()
    if directory:
        entries.mkdir()

    inline = InlineAdapter(Module(Facade))
    selected = load_installed_module("example_b")

    # when
    await Boot(inline).run()
    with pytest.raises(
        FastSproutError,
        match="Invalid module entry-point metadata in example-a",
    ) as caught:
        await Boot(Adapter(selected.module)).run()

    # then
    assert inline.called
    assert isinstance(caught.value.__cause__, OSError)
    assert load_installed_module("example_a").events == []
    assert selected.events == []


@pytest.mark.parametrize(
    "group",
    [
        "console_scripts",
        "fastsprout.implementations",
        "fastsprout.modules",
    ],
)
async def test_unrelated_malformed_metadata_does_not_block_inline_module(
    installed_modules: Path, group: str
) -> None:
    # given
    entries = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entries.write_text(entries.read_text() + f"\n[{group}]\ninvalid\n")

    adapter = InlineAdapter(Module(Facade))

    # when
    await Boot(adapter).run()

    # then
    assert adapter.called


@pytest.mark.parametrize("name", ["a", "b"])
@pytest.mark.parametrize(
    ("group", "kind"),
    [
        ("fastsprout.implementations", "implementation"),
        ("fastsprout.modules", "contract"),
    ],
)
async def test_selected_graph_reports_damaged_module_metadata(
    installed_modules: Path, name: str, group: str, kind: str
) -> None:
    # given
    entries = (
        installed_modules / f"example_{name}-1.0.dist-info/entry_points.txt"
    )
    entries.write_text(entries.read_text() + f"\n[{group}]\ninvalid\n")
    selected = load_installed_module("example_b").module

    # when
    with pytest.raises(
        FastSproutError,
        match=f"Invalid module {kind} metadata in example-{name}",
    ) as error:
        await Boot(Adapter(selected)).run()

    # then
    assert isinstance(error.value.__cause__, (TypeError, ValueError))
    assert load_installed_module("example_a").events == []
    assert load_installed_module("example_b").events == []


@pytest.mark.parametrize("named", [True, False])
@pytest.mark.parametrize(
    ("content", "kind", "cause"),
    [
        (
            b"[fastsprout.modules]\ninvalid\n",
            "contract",
            (TypeError, ValueError),
        ),
        (
            b"[fastsprout.modules]\na = example_a:Public\n\xff",
            "entry-point",
            UnicodeDecodeError,
        ),
    ],
)
async def test_unreadable_contract_only_blocks_its_required_distribution(
    installed_modules: Path,
    named: bool,
    content: bytes,
    kind: str,
    cause: type[Exception] | tuple[type[Exception], ...],
) -> None:
    # given
    entries = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entries.write_bytes(content)
    if not named:
        entries.with_name("METADATA").write_text(
            "Metadata-Version: 2.1\nVersion: 1.0\n"
        )

    class InlineAdapter(Adapter):
        called = False

        async def __call__(self, host: Hostable) -> None:
            self.called = host.get(Facade) is not None

    adapter = InlineAdapter(Module(Facade))
    selected = load_installed_module("example_b")
    message = (
        f"Invalid module {kind} metadata in example-a"
        if named
        else "Missing distribution name for required module example-a"
    )

    # when
    await Boot(adapter).run()
    with pytest.raises(FastSproutError, match=message) as error:
        await Boot(Adapter(selected.module)).run()

    # then
    assert adapter.called
    if named:
        assert isinstance(error.value.__cause__, cause)
    assert load_installed_module("example_a").events == []
    assert selected.events == []


@pytest.mark.parametrize(
    "content",
    [
        b"[fastsprout.implementations]\na = example_a:mod\xffule\n",
        b"[console_scripts]\n[fastsprout.implementations\na = \xff\n",
    ],
)
async def test_invalid_module_encoding_fails_even_with_a_readable_contract(
    installed_modules: Path, content: bytes
) -> None:
    # given
    entries = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entries.write_bytes(
        b"[fastsprout.modules]\na = example_a:Public\n" + content
    )
    selected = load_installed_module("example_b")

    # when
    with pytest.raises(
        FastSproutError,
        match="Invalid module entry-point metadata in example-a",
    ) as caught:
        await Boot(Adapter(selected.module)).run()

    # then
    assert isinstance(caught.value.__cause__, UnicodeDecodeError)
    assert selected.events == []


@pytest.mark.parametrize("group", ["console_scripts", "fastsprout.modules"])
async def test_metadata_damage_does_not_hide_duplicates(
    installed_modules: Path, group: str
) -> None:
    entries = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entries.write_text(
        entries.read_text()
        + f"\n[{group}]\ninvalid\n"
        + "\n[fastsprout.modules]\na = example_a:Public\n"
    )
    selected = load_installed_module("example_b").module

    with pytest.raises(FastSproutError, match="Multiple module entry points"):
        await Boot(Adapter(selected)).run()

    assert load_installed_module("example_a").events == []


@pytest.mark.parametrize("prefix", [True, False])
@pytest.mark.parametrize(
    "bad_line", [b"\xff = example_a:Public", b"b = example_a:Pub\xfflic"]
)
async def test_bad_encoding_preserves_selected_facade_identity(
    installed_modules: Path, prefix: bool, bad_line: bytes
) -> None:
    # given
    entries = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    original = entries.read_bytes()
    invalid = (
        b"[fastsprout.modules]\n" + bad_line + b"\n"
        b"[console_scripts]\xff\n"
        b"inline = fastsprout.modular:Facade\n"
    )
    entries.write_bytes(invalid + original if prefix else original + invalid)
    selected = load_installed_module("example_a")

    class SelectedAdapter(Adapter):
        async def __call__(self, host: Hostable) -> None:
            facade = self.selected[0].facade
            assert isinstance(host.get(facade), facade)

    # when
    await Boot(SelectedAdapter(Module(Facade))).run()
    with pytest.raises(
        FastSproutError,
        match="Invalid module entry-point metadata in example-a",
    ) as error:
        await Boot(SelectedAdapter(selected.module)).run()

    # then
    assert isinstance(error.value.__cause__, UnicodeDecodeError)
    assert selected.events == []


@pytest.mark.parametrize(
    "group", ["fastsprout.modules", IMPLEMENTATION_ENTRY_POINT]
)
@pytest.mark.parametrize("suffix", ["", "] trailing", "]: "])
async def test_invalid_module_header_is_not_a_non_module_dependency(
    installed_modules: Path, group: str, suffix: str
) -> None:
    entries = installed_modules / "example_a-1.0.dist-info/entry_points.txt"
    entries.write_text(f"[{group}{suffix}\na = example_a:Public\n")
    adapter = InlineAdapter(Module(Facade))
    selected = load_installed_module("example_b")

    await Boot(adapter).run()
    with pytest.raises(
        FastSproutError,
        match="Invalid module entry-point metadata in example-a",
    ):
        await Boot(Adapter(selected.module)).run()

    assert adapter.called
    assert load_installed_module("example_a").events == selected.events == []
