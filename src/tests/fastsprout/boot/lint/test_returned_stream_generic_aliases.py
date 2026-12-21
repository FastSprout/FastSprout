"""Check generic aliases for returned streams."""

from pathlib import Path

from tests.tools.test_pylint import lint


def test_generic_alias_wraps_stream_type_arguments(package: Path) -> None:
    # given
    source = package / "generic_alias.py"
    source.write_text(
        "from collections.abc import AsyncIterator\n"
        "from typing import Annotated\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "type Wrapper[T] = Annotated[T, 'data']\n"
        "type Nested[T] = Wrapper[T]\n"
        "def resource(): yield 1\n"
        "@action\n"
        "async def stream(value=Depends(resource)) -> Nested[AsyncIterator[int]]:\n"
        "    return unknown()\n"
        "@action\n"
        "async def values(value=Depends(resource)) -> Nested[list[int]]:\n"
        "    return unknown()\n"
        "async def consume():\n"
        "    await stream()\n"
        "    await values()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [("unmanaged-yield-stream", 15)]


def test_generic_aliases_without_simple_type_arguments(package: Path) -> None:
    # given
    source = package / "generic_alias_variants.py"
    source.write_text(
        "from collections.abc import AsyncIterator\n"
        "from typing import Annotated\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "type Stream[T] = Annotated[AsyncIterator[T], 'data']\n"
        "type Variadic[*Ts] = Annotated[AsyncIterator[int], 'data']\n"
        "def resource(): yield 1\n"
        "@action\n"
        "async def bare(value=Depends(resource)) -> Stream: return unknown()\n"
        "@action\n"
        "async def variadic(value=Depends(resource)) -> Variadic[int]: return unknown()\n"
        "async def consume():\n"
        "    await bare()\n"
        "    await variadic()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [
        ("unmanaged-yield-stream", 13),
        ("unmanaged-yield-stream", 14),
    ]
