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


def test_final_service_reports_nested_stream_with_yield_field(
    package: Path,
) -> None:
    # given
    source = package / "final_service.py"
    source.write_text(
        "from typing import final\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "@action\n"
        "@final\n"
        "class FinalService:\n"
        "    dependency = Depends(resource)\n"
        "    @action\n"
        "    async def stream(self): return items()\n"
        "    @action\n"
        "    async def outer(this): return await this.stream()\n"
        "    @action\n"
        "    async def unknown(this, other):\n"
        "        this = other\n"
        "        return await this.stream()\n"
        "@action\n"
        "class ExtensibleService:\n"
        "    dependency = Depends(resource)\n"
        "    @action\n"
        "    async def stream(self): return items()\n"
        "    @action\n"
        "    async def outer(self): return await self.stream()\n"
        "class SafeService(ExtensibleService):\n"
        "    dependency = None\n"
        "@action\n"
        "@final\n"
        "class FinalChild(ExtensibleService):\n"
        "    @action\n"
        "    async def outer(self): return await self.stream()\n"
        "class CustomizedService(ExtensibleService):\n"
        "    def __init__(self): pass\n"
        "pending = CustomizedService().stream()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [
        ("unmanaged-yield-stream", 13),
        ("unmanaged-yield-stream", 31),
    ]


def test_annotated_type_aliases_identify_returned_streams(
    package: Path,
) -> None:
    # given
    source = package / "stream_aliases.py"
    source.write_text(
        "from collections.abc import AsyncIterator\n"
        "from typing import Annotated\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "type Stream = Annotated[AsyncIterator[int], 'data']\n"
        "type Nested = Stream\n"
        "type Generic[T] = Annotated[AsyncIterator[T], 'data']\n"
        "type Values = Annotated[list[int], 'data']\n"
        "type Recursive = Recursive\n"
        "type Forward = Later\n"
        "type Later = Annotated[AsyncIterator[int], 'data']\n"
        "def resource(): yield 1\n"
        "@action\n"
        "async def stream(value=Depends(resource)) -> Stream: return unknown()\n"
        "@action\n"
        "async def nested(value=Depends(resource)) -> Nested: return unknown()\n"
        "@action\n"
        "async def generic(value=Depends(resource)) -> Generic[int]: return unknown()\n"
        "@action\n"
        "async def quoted(value=Depends(resource)) -> 'Stream': return unknown()\n"
        "@action\n"
        "async def forward(value=Depends(resource)) -> Forward: return unknown()\n"
        "@action\n"
        "async def values(value=Depends(resource)) -> Values: return unknown()\n"
        "@action\n"
        "async def recursive(value=Depends(resource)) -> Recursive: return unknown()\n"
        "async def consume():\n"
        "    await stream()\n"
        "    await nested()\n"
        "    await generic()\n"
        "    await quoted()\n"
        "    await forward()\n"
        "    await values()\n"
        "    await recursive()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [
        ("unmanaged-yield-stream", 28),
        ("unmanaged-yield-stream", 29),
        ("unmanaged-yield-stream", 30),
        ("unmanaged-yield-stream", 31),
        ("unmanaged-yield-stream", 32),
    ]


def test_stream_alias_in_function_body_does_not_change_annotation(
    package: Path,
) -> None:
    # given
    source = package / "shadowed_alias.py"
    source.write_text(
        "from collections.abc import AsyncIterator\n"
        "from typing import Annotated\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "type Result = list[int]\n"
        "def resource(): yield 1\n"
        "@action\n"
        "async def stream(value=Depends(resource)) -> Result:\n"
        "    type Result = Annotated[AsyncIterator[int], 'data']\n"
        "    return unknown()\n"
        "async def consume(): await stream()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert not messages


def test_generic_action_stream_annotation_is_reported(package: Path) -> None:
    # given
    source = package / "generic_action.py"
    source.write_text(
        "from collections.abc import AsyncIterator\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "@action\n"
        "async def stream[T](value=Depends(resource)) -> AsyncIterator[T]:\n"
        "    return unknown()\n"
        "async def consume(): await stream()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [("unmanaged-yield-stream", 8)]
