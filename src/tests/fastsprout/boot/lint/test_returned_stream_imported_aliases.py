"""Check streams described by imported type aliases."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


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
