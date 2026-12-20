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
