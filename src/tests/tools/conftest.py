from pathlib import Path

import pytest


@pytest.fixture
def package(tmp_path: Path) -> Path:
    (tmp_path / "__init__.py").write_text("__all__ = []\n")
    return tmp_path
