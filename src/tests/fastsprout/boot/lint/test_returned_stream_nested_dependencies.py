"""Check streams whose providers have their own yield dependencies."""

from pathlib import Path

from tests.tools.test_pylint import lint


def test_direct_calls_detect_nested_yield_dependencies(package: Path) -> None:
    # given
    source = package / "nested_dependencies.py"
    source.write_text(
        "from collections.abc import AsyncIterator\n"
        "from typing import Annotated\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "def first(value: Annotated[int, Depends(resource)]): return value\n"
        "async def second(*, value=Depends(first)): return value\n"
        "def safe(): return 1\n"
        "def overridden(value: Annotated[int, Depends(resource)] = Depends(safe)): return value\n"
        "class Providers:\n"
        "    @staticmethod\n"
        "    def nested(value=Depends(resource)): return value\n"
        "@unknown\n"
        "def decorated(value=Depends(resource)): return value\n"
        "def cycle_a(value=Depends(cycle_b)): return value\n"
        "def cycle_b(value=Depends(cycle_a)): return value\n"
        "@action\n"
        "async def stream(value=Depends(second)) -> AsyncIterator[int]: return unknown()\n"
        "@action\n"
        "async def regular(value=Depends(safe)) -> AsyncIterator[int]: return unknown()\n"
        "@action\n"
        "async def uncertain(value=Depends(decorated)) -> AsyncIterator[int]: return unknown()\n"
        "@action\n"
        "async def cyclic(value=Depends(cycle_a)) -> AsyncIterator[int]: return unknown()\n"
        "@action\n"
        "async def safe_nested(value=Depends(overridden)) -> AsyncIterator[int]: return unknown()\n"
        "@action\n"
        "async def static_nested(value=Depends(Providers.nested)) -> AsyncIterator[int]: return unknown()\n"
        "async def consume():\n"
        "    await stream()\n"
        "    await stream(1)\n"
        "    await regular()\n"
        "    await uncertain()\n"
        "    await cyclic()\n"
        "    await safe_nested()\n"
        "    await static_nested()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [
        ("unmanaged-yield-stream", 30),
        ("unmanaged-yield-stream", 36),
    ]
