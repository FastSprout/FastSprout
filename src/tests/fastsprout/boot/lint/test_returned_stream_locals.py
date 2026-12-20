"""Check returned streams saved to local names."""

from pathlib import Path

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
