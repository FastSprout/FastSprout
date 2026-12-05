"""Check facade diagnostics through a generated project's own configuration."""

import os
import subprocess
import sys
from pathlib import Path

from .conftest import ModuleCase


def test_facade_check(project: Path, module_case: ModuleCase) -> None:
    # given
    metadata = project / f"{module_case.package}-0.1.0.dist-info"
    metadata.mkdir()
    (metadata / "entry_points.txt").write_text(
        "[fastsprout.modules]\n"
        f"module = {module_case.package}.facade:{module_case.facade}\n"
    )
    target = project / f"src/{module_case.package}/domain/__init__.py"
    target.write_text(
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n"
        f"    from {module_case.package}.facade import PriceRequest\n"
        f"    from {module_case.package}.facade import Depends\n"
    )

    # when
    checked = subprocess.run(
        [sys.executable, "-m", "pylint", "--persistent=n", str(target)],
        cwd=project,
        env={
            **os.environ,
            "PYTHONPATH": os.pathsep.join(map(str, (project, project / "src"))),
        },
        capture_output=True,
        text=True,
        check=False,
    )

    # then
    assert checked.returncode == 16, checked.stdout + checked.stderr
    assert ":4:4: C9503: Depends is not exported" in checked.stdout
    assert "PriceRequest is not exported" not in checked.stdout
