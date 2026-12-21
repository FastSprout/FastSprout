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


def test_repeated_and_recursive_generic_aliases(package: Path) -> None:
    # given
    source = package / "repeated_aliases.py"
    source.write_text(
        "from collections.abc import AsyncIterator\n"
        "from typing import Annotated\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "type Wrapper[T] = Annotated[T, 'data']\n"
        "type Double[T] = Wrapper[Wrapper[T]]\n"
        "type Recursive[T] = Wrapper[Recursive[T]]\n"
        "type First[T] = Second[T]\n"
        "type Second[T] = Wrapper[First[T]]\n"
        "def resource(): yield 1\n"
        "@action\n"
        "async def once(value=Depends(resource)) -> Wrapper[Wrapper[AsyncIterator[int]]]: return unknown()\n"
        "@action\n"
        "async def twice(value=Depends(resource)) -> Double[Double[AsyncIterator[int]]]: return unknown()\n"
        "@action\n"
        "async def values(value=Depends(resource)) -> Double[Double[list[int]]]: return unknown()\n"
        "@action\n"
        "async def recursive(value=Depends(resource)) -> Recursive[int]: return unknown()\n"
        "@action\n"
        "async def cycle(value=Depends(resource)) -> First[int]: return unknown()\n"
        "async def consume():\n"
        "    await once()\n"
        "    await twice()\n"
        "    await values()\n"
        "    await recursive()\n"
        "    await cycle()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [
        ("unmanaged-yield-stream", 22),
        ("unmanaged-yield-stream", 23),
    ]
