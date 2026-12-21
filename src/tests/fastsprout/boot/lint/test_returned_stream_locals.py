"""Check returned streams saved to local names."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


def test_local_stream_result_is_reported_without_guessing(
    package: Path,
) -> None:
    source = package / "stream_locals.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource():\n"
        "    yield 1\n"
        "async def items():\n"
        "    yield 1\n"
        "@action\n"
        "async def stream(value=Depends(resource)):\n"
        "    result = items()\n"
        "    return result\n"
        "@action\n"
        "async def ambiguous(flag, value=Depends(resource)):\n"
        "    result = items()\n"
        "    if flag: result = unknown()\n"
        "    return result\n"
        "async def consume():\n"
        "    await stream()\n"
        "    await ambiguous(True)\n"
    )
    assert lint(source, "--disable=all", "--enable=unmanaged-yield-stream") == [
        ("unmanaged-yield-stream", 17)
    ]


def test_annotated_async_iterables_are_reported(package: Path) -> None:
    source = package / "stream_types.py"
    source.write_text(
        "from collections.abc import AsyncIterable as Stream, Iterator\n"
        "from typing import AsyncIterator\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource():\n"
        "    yield 1\n"
        "@action\n"
        "async def typed(value=Depends(resource)) -> AsyncIterator[int]:\n"
        "    return unknown()\n"
        "@action\n"
        "async def alias(value=Depends(resource)) -> Stream[int]:\n"
        "    return unknown()\n"
        "@action\n"
        "async def other(value=Depends(resource)) -> Iterator[int]:\n"
        "    return unknown()\n"
        "async def consume():\n"
        "    await typed()\n"
        "    await typed(value=1)\n"
        "    await alias()\n"
        "    await other()\n"
    )
    assert lint(source, "--disable=all", "--enable=unmanaged-yield-stream") == [
        ("unmanaged-yield-stream", 17),
        ("unmanaged-yield-stream", 19),
    ]


@pytest.mark.parametrize(
    "annotation",
    [
        "Annotated[AsyncIterator[int], 'data']",
        "Annotated[Annotated[AsyncIterator[int], 'inner'], 'outer']",
        "'AsyncIterator[int]'",
        "\"Annotated[AsyncIterator[int], 'data']\"",
    ],
)
def test_annotated_and_quoted_stream_types_are_reported(
    package: Path, annotation: str
) -> None:
    # given
    source = package / "annotated_stream.py"
    source.write_text(
        "from typing import Annotated, AsyncIterator\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource():\n"
        "    yield 1\n"
        "@action\n"
        f"async def stream(value=Depends(resource)) -> {annotation}:\n"
        "    return unknown()\n"
        "@action\n"
        "async def values(value=Depends(resource)) -> Annotated[list[int], 'data']:\n"
        "    return unknown()\n"
        "async def consume():\n"
        "    await stream()\n"
        "    await stream(value=1)\n"
        "    await values()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [("unmanaged-yield-stream", 13)]


@pytest.mark.parametrize(
    "annotation",
    ["list[int]", "AsyncIterator[", "Missing", "tuple[\n int, #@\n str, #@\n]"],
)
def test_unknown_string_annotations_are_not_guessed(
    package: Path, annotation: str
) -> None:
    source = package / "unknown_stream_type.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "@action\n"
        f"async def stream(value=Depends(resource)) -> {annotation!r}:\n"
        "    return unknown()\n"
        "async def consume():\n"
        "    await stream()\n"
    )
    assert not lint(source, "--disable=all", "--enable=unmanaged-yield-stream")


def test_string_annotation_ignores_function_local_shadowing(
    package: Path,
) -> None:
    source = package / "shadowed_stream_type.py"
    source.write_text(
        "from collections.abc import Iterator\n"
        "from typing import AsyncIterator\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "@action\n"
        "async def stream(value=Depends(resource)) -> 'Iterator[int]':\n"
        "    Iterator = AsyncIterator\n"
        "    return unknown()\n"
        "async def consume():\n"
        "    await stream()\n"
    )
    assert not lint(source, "--disable=all", "--enable=unmanaged-yield-stream")
