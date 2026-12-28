"""Check coverage in generated projects."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from fastsprout.boot.scaffold import Layer, generate_module


@pytest.mark.parametrize(
    ("layers", "standalone"),
    [
        ((), False),
        ((), True),
        ((Layer.ACTIONS,), False),
        ((Layer.DATA,), False),
        ((Layer.DATA_SQL,), False),
        ((Layer.EVENTS,), False),
        ((Layer.DATA_SQL, Layer.EVENTS), False),
    ],
)
def test_generated_project_requires_full_coverage(
    tmp_path: Path, layers: tuple[Layer, ...], standalone: bool
) -> None:
    # given
    project = tmp_path / "module"
    generate_module(
        "example",
        project,
        layers=layers,
        standalone=standalone,
        lock=False,
        git=False,
    )
    env = {**os.environ, "PYTHONPATH": str(project / "src")}
    command = [sys.executable, "-m", "pytest", "-q"]

    # when
    covered = subprocess.run(
        command,
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    (project / "src/example/uncovered.py").write_text(
        "def missing_test() -> int:\n    return 1\n"
    )
    uncovered = subprocess.run(
        command,
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    # then
    assert covered.returncode == 0, covered.stdout + covered.stderr
    assert uncovered.returncode != 0
    assert "Required test coverage of 100" in uncovered.stdout


def test_generated_project_has_complete_public_types(tmp_path: Path) -> None:
    # given
    project = tmp_path / "module"
    generate_module(
        "example", project, layers=(Layer.ACTIONS,), lock=False, git=False
    )
    env = {**os.environ, "PYTHONPATH": str(project / "src")}
    command = ["basedpyright", "--verifytypes", "example", "--ignoreexternal"]

    # when
    typed = subprocess.run(
        command,
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    (project / "src/example/untyped.py").write_text(
        "def missing_annotation(value):\n    return value\n"
    )
    untyped = subprocess.run(
        command,
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    # then
    assert typed.returncode == 0, typed.stdout + typed.stderr
    assert "Type completeness score: 100%" in typed.stdout
    assert (
        "basedpyright --verifytypes example --ignoreexternal"
        in (project / ".pre-commit-config.yaml").read_text()
    )
    assert untyped.returncode != 0
    assert "Type annotation for parameter" in untyped.stdout
