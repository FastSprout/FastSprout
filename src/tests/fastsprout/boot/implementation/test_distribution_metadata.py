"""Diagnostics for installed distribution metadata."""

import sys
from importlib import import_module
from itertools import pairwise
from pathlib import Path

import pytest
from pydantic_settings import BaseSettings

from fastsprout.boot.implementation import Boot
from fastsprout.boot.protocols import Hostable
from fastsprout.core import FastSproutError
from fastsprout.modular import Facadeable, Module, Moduleable


class Inline:
    @classmethod
    def __help__(cls) -> str:
        return "Inline"


class Adapter:
    def __init__(
        self, module: Moduleable[Facadeable, BaseSettings] | None = None
    ) -> None:
        self.modules: tuple[Moduleable[Facadeable, BaseSettings], ...] = (
            Module(Inline) if module is None else module,
        )
        self.called = False

    def include(self, *modules: Moduleable[Facadeable, BaseSettings]) -> None:
        self.modules += modules

    async def __call__(self, host: Hostable) -> None:
        self.called = host.active


@pytest.mark.parametrize("name", ["", "Name: \n"])
async def test_unrelated_nameless_module_does_not_block_startup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    # given
    info = tmp_path / "nameless-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        f"Metadata-Version: 2.1\n{name}Version: 1.0\n"
    )
    (info / "entry_points.txt").write_text(
        "[fastsprout.modules]\na = broken:Public\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    adapter = Adapter()

    # when
    await Boot(adapter).run()

    # then
    assert adapter.called


@pytest.mark.parametrize(
    ("name", "target"), [("a", "example-a"), ("b", r"example_b\.Public")]
)
async def test_undecodable_distribution_metadata_is_scoped_to_its_module(
    installed_modules: Path, name: str, target: str
) -> None:
    # given
    metadata_file = (
        installed_modules / f"example_{name}-1.0.dist-info" / "METADATA"
    )
    metadata_file.write_bytes(metadata_file.read_bytes() + b"\xff")
    inline = Adapter()
    consumer = Adapter(import_module("example_b").module)

    # when
    await Boot(inline).run()
    with pytest.raises(
        FastSproutError, match=f"Cannot read distribution metadata for {target}"
    ) as caught:
        await Boot(consumer).run()

    # then
    assert inline.called
    assert not consumer.called
    assert isinstance(caught.value.__cause__, UnicodeDecodeError)
    assert import_module("example_a").events == []
    assert import_module("example_b").events == []


@pytest.mark.parametrize("name", ["a", "b"])
@pytest.mark.parametrize("empty_name", [False, True])
async def test_selected_or_required_module_without_name_fails_before_startup(
    installed_modules: Path, name: str, empty_name: bool
) -> None:
    # given
    selected = import_module("example_b").module
    metadata_file = (
        installed_modules / f"example_{name}-1.0.dist-info" / "METADATA"
    )
    metadata_file.write_text(
        "\n".join(
            line
            for line in metadata_file.read_text().splitlines()
            if not line.startswith("Name:")
        )
        + ("\nName: \n" if empty_name else "\n")
    )
    adapter = Adapter(selected)

    # when
    with pytest.raises(FastSproutError, match="Missing distribution name"):
        await Boot(adapter).run()

    # then
    assert not adapter.called
    assert import_module("example_a").events == []
    assert import_module("example_b").events == []


async def test_nameless_distribution_without_module_entry_is_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    info = tmp_path / "nameless-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nVersion: 1.0\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    adapter = Adapter()

    # when
    await Boot(adapter).run()

    # then
    assert adapter.called


async def test_required_facade_also_exposed_by_nameless_distribution(
    installed_modules: Path,
) -> None:
    # given
    info = installed_modules / "alias-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nVersion: 1.0\n")
    (info / "entry_points.txt").write_text(
        "[fastsprout.modules]\na = example_a:Public\n"
    )
    adapter = Adapter(import_module("example_b").module)

    # when
    with pytest.raises(FastSproutError, match="Missing distribution name"):
        await Boot(adapter).run()

    # then
    assert not adapter.called
    assert import_module("example_a").events == []


@pytest.mark.parametrize("entry", ["a = missing_module:Public", "invalid"])
async def test_required_nameless_distribution_precedes_named_copy(
    installed_modules: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    entry: str,
) -> None:
    # given
    root = tmp_path / "earlier"
    info = root / "example_a-1.0.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text("Metadata-Version: 2.1\nVersion: 1.0\n")
    (info / "entry_points.txt").write_text(f"[fastsprout.modules]\n{entry}\n")
    monkeypatch.syspath_prepend(str(root))
    adapter = Adapter(import_module("example_b").module)

    # when
    with pytest.raises(FastSproutError, match="Missing distribution name"):
        await Boot(adapter).run()

    # then
    assert not adapter.called
    assert import_module("example_a").events == []


@pytest.mark.parametrize("ambiguous_dependency", [False, True])
async def test_unrelated_nameless_and_ambiguous_distributions(
    installed_modules: Path, ambiguous_dependency: bool
) -> None:
    # given
    nameless = installed_modules / "nameless-1.0.dist-info"
    nameless.mkdir()
    (nameless / "METADATA").write_text("Metadata-Version: 2.1\nVersion: 1.0\n")
    (nameless / "entry_points.txt").write_text(
        "[fastsprout.modules]\na = missing_module:Public\n"
    )
    unrelated = installed_modules / "unrelated-1.0.dist-info"
    unrelated.mkdir()
    (unrelated / "METADATA").write_text("Name: unrelated\nVersion: 1.0\n")
    (unrelated / "entry_points.txt").write_text(
        "[fastsprout.modules]\na = missing_module:A\nb = missing_module:B\n"
    )
    if ambiguous_dependency:
        entries = (
            installed_modules / "example_a-1.0.dist-info" / "entry_points.txt"
        )
        entries.write_text(
            entries.read_text().replace(
                "[fastsprout.implementations]",
                "other = example_a:Public\n[fastsprout.implementations]",
            )
        )
    adapter = Adapter(import_module("example_b").module)

    # when
    if ambiguous_dependency:
        with pytest.raises(
            FastSproutError, match="Multiple module entry points in example-a"
        ):
            await Boot(adapter).run()
    else:
        await Boot(adapter).run()

    # then
    assert adapter.called is not ambiguous_dependency
    if ambiguous_dependency:
        assert import_module("example_a").events == []
        assert import_module("example_b").events == []


async def test_unrelated_nameless_valid_module_is_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    (tmp_path / "unrelated_module.py").write_text(
        "class Facade:\n"
        "    @classmethod\n"
        "    def __help__(cls):\n"
        "        return 'Unrelated'\n"
    )
    info = tmp_path / "unrelated-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nVersion: 1.0\n")
    (info / "entry_points.txt").write_text(
        "[fastsprout.modules]\na = unrelated_module:Facade\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    adapter = Adapter()

    # when
    await Boot(adapter).run()

    # then
    assert adapter.called


async def test_unrelated_nameless_module_does_not_hide_dependency_cycle(
    installed_modules: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    monkeypatch.delitem(sys.modules, "example_c", raising=False)
    nameless = installed_modules / "nameless-1.0.dist-info"
    nameless.mkdir()
    (nameless / "METADATA").write_text("Version: 1.0\n")
    (nameless / "entry_points.txt").write_text(
        "[fastsprout.modules]\na = missing_module:Public\n"
    )
    (installed_modules / "example_c.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "class Public(Facade): pass\n"
        "module = Module(Public)\n"
    )
    info = installed_modules / "example_c-1.0.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        "Name: example-c\nVersion: 1.0\nRequires-Dist: example-b>=1\n"
    )
    (info / "entry_points.txt").write_text(
        "[fastsprout.modules]\nc = example_c:Public\n"
        "[fastsprout.implementations]\nc = example_c:module\n"
    )
    metadata = installed_modules / "example_a-1.0.dist-info" / "METADATA"
    metadata.write_text(metadata.read_text() + "Requires-Dist: example-c>=1\n")
    adapter = Adapter(import_module("example_b").module)

    # when
    with pytest.raises(
        FastSproutError, match="Cyclic module dependencies"
    ) as error:
        await Boot(adapter).run()

    # then
    path = str(error.value).removeprefix("Cyclic module dependencies: ")
    facades = path.split(" -> ")
    assert facades[0] == facades[-1]
    assert set(pairwise(facades)) == {
        ("example_a.Public", "example_c.Public"),
        ("example_b.Public", "example_a.Public"),
        ("example_c.Public", "example_b.Public"),
    }
    assert not adapter.called
    assert import_module("example_a").events == []
