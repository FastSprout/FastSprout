from pathlib import Path

import pytest

from .test_pylint import lint


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "from typing import Protocol\nclass Storage(Protocol): pass\n",
            [("protocol-name", 2)],
        ),
        ("from typing import Protocol as P\nclass Storageable(P): pass\n", []),
        (
            "import typing as t\nclass Storage(t.Protocol): pass\n",
            [("protocol-name", 2)],
        ),
        (
            "from typing import Protocol\nclass Storage[T](Protocol[T]): pass\n",
            [("protocol-name", 2)],
        ),
        ("class Protocol: pass\nclass Storage(Protocol): pass\n", []),
    ],
)
def test_protocol_name(
    tmp_path: Path, source: str, expected: list[tuple[str, int]]
) -> None:
    path = tmp_path / "sample.py"
    path.write_text(source)
    assert lint(path, "--disable=all", "--enable=protocol-name") == expected
