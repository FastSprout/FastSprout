"""Generated projects have working Git hooks without a manual install step."""

import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

from fastsprout.boot.scaffold import generate_module
from fastsprout.boot.scaffold.git import initialize_repository
from fastsprout.core import FastSproutError
from fastsprout.testing.core import then, when


@pytest.fixture
def git_project(tmp_path: Path) -> Path:
    return generate_module("example", tmp_path / "example", lock=False)


@pytest.fixture(params=[False, True], ids=["standalone", "nested"])
def commit_project(tmp_path: Path, request: pytest.FixtureRequest) -> Path:
    if request.param:
        subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    return generate_module("example", tmp_path / "example", lock=False)


class TestAutomaticGit:
    def test_standalone(self, git_project: Path) -> None:
        # given
        project = git_project

        # when
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=project,
            check=True,
            capture_output=True,
            text=True,
        )

        # then
        assert Path(result.stdout.strip()) == project
        assert (project / ".git/hooks/pre-commit").is_file()

    def test_ignores_ci_build_cache(self, git_project: Path) -> None:
        # given
        cache_file = ".uv-cache/archive-v0/example"

        # when
        result = subprocess.run(
            ["git", "check-ignore", cache_file],
            cwd=git_project,
            check=False,
            capture_output=True,
            text=True,
        )

        # then
        assert result.returncode == 0

    def test_existing_repository(self, tmp_path: Path) -> None:
        # given
        subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)

        config = tmp_path / ".pre-commit-config.yaml"
        config.write_text("repos: []\n")

        # when
        first = generate_module("first", tmp_path / "first", lock=False)
        before = (tmp_path / ".git/hooks/pre-commit").read_bytes()
        second = generate_module("second", tmp_path / "second", lock=False)

        # then
        assert not (first / ".git").exists()
        assert not (second / ".git").exists()
        assert (tmp_path / ".git/hooks/pre-commit").read_bytes() == before
        assert config.read_text() == "repos: []\n"
        assert not (tmp_path / "prek.toml").exists()

    def test_disabled(self, tmp_path: Path) -> None:
        # given
        destination = tmp_path / "example"

        # when
        project = generate_module("example", destination, lock=False, git=False)

        # then
        assert not (project / ".git").exists()

    @when("a real Git commit invokes the hook installed during generation")
    def committed(
        self, commit_project: Path
    ) -> subprocess.CompletedProcess[str]:
        invalid = "src/example/broken.py"
        (commit_project / invalid).write_text("def broken(:\n")
        subprocess.run(["git", "add", invalid], cwd=commit_project, check=True)
        environment = os.environ.copy()
        environment.pop("PREK_SKIP", None)
        environment.pop("SKIP", None)
        environment["PATH"] = os.pathsep.join(
            (str(Path(sys.executable).parent), os.environ.get("PATH", ""))
        )
        environment["UV_NO_SYNC"] = "1"
        environment["UV_PROJECT_ENVIRONMENT"] = sys.prefix
        return subprocess.run(
            [
                "git",
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-m",
                "Check automatic hooks",
            ],
            cwd=commit_project,
            capture_output=True,
            text=True,
            check=False,
            env=environment,
        )

    @then("invalid Python is rejected without running prek install manually")
    def test_commit_rejected(
        self, committed: subprocess.CompletedProcess[str]
    ) -> None:
        assert committed.returncode != 0
        output = committed.stdout + committed.stderr
        assert "hook id: ruff-check" in output, output
        assert "invalid-syntax" in output
        assert "src/example/broken.py" in output

    @pytest.mark.parametrize("init_failure", [False, True])
    def test_setup_failure(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        init_failure: bool,
    ) -> None:
        # given
        def failed(
            command: Sequence[str],
            *,
            cwd: Path,
            capture_output: bool,
            text: bool,
            check: bool,
        ) -> subprocess.CompletedProcess[str]:
            if command[1] == "rev-parse":
                return subprocess.CompletedProcess(
                    command, int(init_failure), str(tmp_path), ""
                )
            return subprocess.CompletedProcess(command, 1, "", "setup failed")

        monkeypatch.setattr(
            "fastsprout.boot.scaffold.git.subprocess.run", failed
        )

        # when
        with pytest.raises(FastSproutError, match="setup failed"):
            initialize_repository(tmp_path)
