"""Check streams described by imported type aliases."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


def test_dependency_annotation_aliases(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    (package / "dependency_aliases.py").write_text(
        "from typing import Annotated, TypeAlias\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "type Value = Annotated[int, Depends(resource)]\n"
        "type Wrapper[T] = Annotated[T, 'metadata']\n"
        "type Injected[T] = Annotated[T, Depends(resource)]\n"
        "type Cyclic = Cyclic\n"
        "type Plain = Annotated[int, 'metadata']\n"
        "Legacy: TypeAlias = Annotated[int, Depends(resource)]\n"
        "Implicit = Annotated[int, Depends(resource)]\n"
        "Indirect = Implicit\n"
        "raise RuntimeError('must not import provider code')\n"
    )
    (package / "dependency_reexports.py").write_text(
        "from dependency_aliases import Value as Reexported, Indirect as Reimplicit\n"
    )
    monkeypatch.syspath_prepend(str(package))
    source = package / "dependency_consumer.py"
    source.write_text(
        "from dependency_aliases import Value, Wrapper, Injected, Cyclic, Plain, Legacy, Indirect\n"
        "import dependency_aliases as aliases\n"
        "from dependency_reexports import Reexported, Reimplicit\n"
        "from fastsprout.actions import action\n"
        "async def items(): yield 1\n"
        "@action\n"
        "async def direct(value: Value): return items()\n"
        "@action\n"
        "async def nested(value: Wrapper[Value]): return items()\n"
        "@action\n"
        "async def generic(value: Injected[int]): return items()\n"
        "@action\n"
        "async def cyclic(value: Cyclic): return items()\n"
        "@action\n"
        "async def shadowed(value: Value):\n"
        "    Value = int\n"
        "    return items()\n"
        "async def consume():\n"
        "    await direct()\n"
        "    await nested()\n"
        "    await generic()\n"
        "    await cyclic()\n"
        "    await shadowed()\n"
        "    await direct(1)\n"
        "    await plain()\n"
        "    await legacy()\n"
        "    await via_module()\n"
        "    await reexported()\n"
        "    await quoted()\n"
        "    await invalid()\n"
        "    await implicit()\n"
        "    await reimplicit()\n"
        "@action\n"
        "async def plain(value: Plain): return items()\n"
        "@action\n"
        "async def legacy(value: Legacy): return items()\n"
        "@action\n"
        "async def via_module(value: aliases.Value): return items()\n"
        "@action\n"
        "async def reexported(value: Reexported): return items()\n"
        "@action\n"
        "async def quoted(value: 'Value'): return items()\n"
        "@action\n"
        "async def invalid(value: '['): return items()\n"
        "@action\n"
        "async def implicit(value: Indirect): return items()\n"
        "@action\n"
        "async def reimplicit(value: Reimplicit): return items()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [
        ("unmanaged-yield-stream", 19),
        ("unmanaged-yield-stream", 20),
        ("unmanaged-yield-stream", 21),
        ("unmanaged-yield-stream", 26),
        ("unmanaged-yield-stream", 27),
        ("unmanaged-yield-stream", 28),
        ("unmanaged-yield-stream", 29),
        ("unmanaged-yield-stream", 31),
        ("unmanaged-yield-stream", 32),
    ]


def test_imported_stream_aliases_are_reported(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    (package / "fixture_stream_aliases.py").write_text(
        "from collections.abc import AsyncIterator\n"
        "from typing import Annotated\n"
        "type Stream = Annotated[AsyncIterator[int], 'data']\n"
        "type Wrapper[T] = Annotated[T, 'data']\n"
        "type Values = Annotated[list[int], 'data']\n"
    )
    (package / "public_stream_aliases.py").write_text(
        "from fixture_stream_aliases import Stream as Renamed\n"
    )
    monkeypatch.syspath_prepend(str(package))
    source = package / "consumer.py"
    source.write_text(
        "from collections.abc import AsyncIterator\n"
        "from fixture_stream_aliases import Stream as Imported, Wrapper\n"
        "import fixture_stream_aliases as aliases\n"
        "from public_stream_aliases import Renamed\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "@action\n"
        "async def direct(value=Depends(resource)) -> Imported: return unknown()\n"
        "@action\n"
        "async def module(value=Depends(resource)) -> aliases.Stream: return unknown()\n"
        "@action\n"
        "async def generic(value=Depends(resource)) -> Wrapper[AsyncIterator[int]]: return unknown()\n"
        "@action\n"
        "async def quoted(value=Depends(resource)) -> 'aliases.Stream': return unknown()\n"
        "@action\n"
        "async def reexported(value=Depends(resource)) -> Renamed: return unknown()\n"
        "@action\n"
        "async def values(value=Depends(resource)) -> aliases.Values: return unknown()\n"
        "async def consume():\n"
        "    await direct()\n"
        "    await module()\n"
        "    await generic()\n"
        "    await quoted()\n"
        "    await reexported()\n"
        "    await values()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [
        ("unmanaged-yield-stream", 21),
        ("unmanaged-yield-stream", 22),
        ("unmanaged-yield-stream", 23),
        ("unmanaged-yield-stream", 24),
        ("unmanaged-yield-stream", 25),
    ]


def test_missing_and_cyclic_imports_are_not_guessed(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    (package / "stream_cycle_a.py").write_text(
        "from stream_cycle_b import Stream\n"
    )
    (package / "stream_cycle_b.py").write_text(
        "from stream_cycle_a import Stream\n"
    )
    monkeypatch.syspath_prepend(str(package))
    source = package / "unknown_imports.py"
    source.write_text(
        "from unavailable_stream_package import Stream as Missing\n"
        "from stream_cycle_a import Stream as Cyclic\n"
        "import unavailable_stream_package as missing\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "@action\n"
        "async def direct(value=Depends(resource)) -> Missing: return unknown()\n"
        "@action\n"
        "async def module(value=Depends(resource)) -> missing.Stream: return unknown()\n"
        "@action\n"
        "async def cyclic(value=Depends(resource)) -> Cyclic: return unknown()\n"
        "async def consume():\n"
        "    await direct()\n"
        "    await module()\n"
        "    await cyclic()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert not messages


def test_legacy_type_aliases_are_reported_without_importing_code(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    (package / "legacy_stream_aliases.py").write_text(
        "from collections.abc import AsyncIterator\n"
        "from typing import Annotated, TypeAlias\n"
        "Stream: TypeAlias = Annotated[AsyncIterator[int], 'data']\n"
        "Values: TypeAlias = Annotated[list[int], 'data']\n"
        "raise RuntimeError('must not import provider code')\n"
    )
    (package / "legacy_public_aliases.py").write_text(
        "from legacy_stream_aliases import Stream as Renamed\n"
    )
    monkeypatch.syspath_prepend(str(package))
    source = package / "legacy_consumer.py"
    source.write_text(
        "from collections.abc import AsyncIterator\n"
        "from typing import Annotated, TypeAlias\n"
        "from legacy_stream_aliases import Stream as Imported\n"
        "import legacy_stream_aliases as aliases\n"
        "from legacy_public_aliases import Renamed\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "Local: TypeAlias = Annotated[AsyncIterator[int], 'data']\n"
        "Ordinary: object = Annotated[AsyncIterator[int], 'data']\n"
        "def resource(): yield 1\n"
        "@action\n"
        "async def local(value=Depends(resource)) -> Local: return unknown()\n"
        "@action\n"
        "async def direct(value=Depends(resource)) -> Imported: return unknown()\n"
        "@action\n"
        "async def module(value=Depends(resource)) -> aliases.Stream: return unknown()\n"
        "@action\n"
        "async def reexported(value=Depends(resource)) -> Renamed: return unknown()\n"
        "@action\n"
        "async def values(value=Depends(resource)) -> aliases.Values: return unknown()\n"
        "@action\n"
        "async def ordinary(value=Depends(resource)) -> Ordinary: return unknown()\n"
        "async def consume():\n"
        "    await local()\n"
        "    await direct()\n"
        "    await module()\n"
        "    await reexported()\n"
        "    await values()\n"
        "    await ordinary()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [
        ("unmanaged-yield-stream", 24),
        ("unmanaged-yield-stream", 25),
        ("unmanaged-yield-stream", 26),
        ("unmanaged-yield-stream", 27),
    ]
