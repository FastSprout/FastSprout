"""Check legacy generic aliases without evaluating provider code."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


def test_legacy_generic_aliases_preserve_type_argument_scope(
    package: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    (package / "legacy_generics.py").write_text(
        "from typing import Annotated, TypeAlias, TypeVar\n"
        "T = TypeVar('T')\n"
        "Metadata = TypeVar('Metadata')\n"
        "Wrapper: TypeAlias = Annotated[T, Metadata]\n"
        "Nested: TypeAlias = Annotated[Wrapper[T], 'data']\n"
        "type Select[A, B] = A\n"
        "Pair: TypeAlias = Select[T, Metadata]\n"
        "def factory(): return int\n"
        "NotTypeVar = factory()\n"
        "Ordinary: TypeAlias = tuple[T, str]\n"
        "Unknown: TypeAlias = Unavailable[T]\n"
        "Misleading: TypeAlias = Annotated[NotTypeVar, 'data']\n"
        "raise RuntimeError('must not import provider code')\n"
    )
    monkeypatch.syspath_prepend(str(package))
    source = package / "generic_consumer.py"
    source.write_text(
        "from collections.abc import AsyncIterator\n"
        "from legacy_generics import Misleading, Nested, Ordinary, Pair, Unknown, Wrapper\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "@action\n"
        "async def direct(value=Depends(resource)) -> Wrapper[AsyncIterator[int]]: return unknown()\n"
        "@action\n"
        "async def nested(value=Depends(resource)) -> Nested[Wrapper[AsyncIterator[int]]]: return unknown()\n"
        "@action\n"
        "async def values(value=Depends(resource)) -> Nested[list[int]]: return unknown()\n"
        "async def consume():\n"
        "    await direct()\n"
        "    await nested()\n"
        "    await values()\n"
        "@action\n"
        "async def ordinary(value=Depends(resource)) -> Ordinary[int]: return unknown()\n"
        "@action\n"
        "async def unknown(value=Depends(resource)) -> Unknown[int]: return unknown()\n"
        "@action\n"
        "async def misleading(value=Depends(resource)) -> Misleading[AsyncIterator[int]]: return unknown()\n"
        "async def consume_others():\n"
        "    await ordinary()\n"
        "    await unknown()\n"
        "    await misleading()\n"
        "@action\n"
        "async def pair(value=Depends(resource)) -> Pair[AsyncIterator[int], str]: return unknown()\n"
        "@action\n"
        "async def pair_values(value=Depends(resource)) -> Pair[str, AsyncIterator[int]]: return unknown()\n"
        "async def consume_pair():\n"
        "    await pair()\n"
        "    await pair_values()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [
        ("unmanaged-yield-stream", 13),
        ("unmanaged-yield-stream", 14),
        ("unmanaged-yield-stream", 31),
    ]
