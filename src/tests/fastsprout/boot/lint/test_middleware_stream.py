"""Check middleware stream dependencies."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


@pytest.mark.parametrize("marker", ["Middleware", "Audit"])
def test_middleware_yield_fields_are_reported(
    package: Path, marker: str
) -> None:
    source = package / "middleware_stream.py"
    source.write_text(
        "from fastsprout.core import Middleware\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class Audit(Middleware): pass\n"
        "def audit():\n"
        "    yield 1\n"
        "async def items():\n"
        "    yield 1\n"
        "@rest\n"
        "class ItemsService:\n"
        f"    audit = {marker}(audit, on_result=print)\n"
        "    @rest.query\n"
        "    async def stream(self):\n"
        "        return items()\n"
        "async def consume():\n"
        "    await ItemsService().stream()\n"
    )
    assert lint(source, "--disable=all", "--enable=unmanaged-yield-stream") == [
        ("unmanaged-yield-stream", 15)
    ]
