"""Exercise the isolated settings export command."""

import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from fastsprout.boot.cli import boot


class TestSettingsExportCLI:
    @pytest.mark.parametrize(
        "conflict", ["env", "docs", "generated", "configuration", "directory"]
    )
    def test_conflicting_output_paths_preserve_existing_files(
        self,
        conflict: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # given
        def exported(
            command: list[str], **_kwargs: object
        ) -> subprocess.CompletedProcess[str]:
            Path(command[5]).write_text('["new environment", "new reference"]')
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

        monkeypatch.setattr(subprocess, "run", exported)
        monkeypatch.chdir(tmp_path)
        outside = tmp_path / "outside"
        outside.mkdir()
        authored = outside / "authored.md"
        authored.write_text("keep authored")
        dotenv = tmp_path / ".env.example"
        if conflict == "env":
            dotenv.symlink_to(authored)
        else:
            dotenv.write_text("keep environment")
            paths = {
                "docs": tmp_path / "docs",
                "generated": tmp_path / "docs/generated",
                "configuration": tmp_path / "docs/generated/configuration.md",
                "directory": tmp_path / "docs/generated/configuration.md",
            }
            target = paths[conflict]
            target.parent.mkdir(parents=True, exist_ok=True)
            if conflict == "directory":
                target.mkdir()
            else:
                target.symlink_to(
                    outside if conflict in {"docs", "generated"} else authored,
                    target_is_directory=conflict in {"docs", "generated"},
                )

        # when
        result = CliRunner().invoke(
            boot, ["boot", "settings", "--application", "unused:app"]
        )

        # then
        assert result.exit_code != 0
        assert "overwrite" in result.output
        assert authored.read_text() == "keep authored"
        assert dotenv.read_text() == (
            "keep authored" if conflict == "env" else "keep environment"
        )

    def test_selected_module_and_dependencies_are_isolated(
        self, installed_modules: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        first = installed_modules / "example_a.py"
        first.write_text(
            first.read_text()
            + "\nfrom pathlib import Path\n"
            + "from pydantic import Field, SecretStr\n"
            + "from pydantic_settings import BaseSettings, SettingsConfigDict\n"
            + "class Settings(BaseSettings):\n"
            + "    model_config = SettingsConfigDict(env_prefix='A_')\n"
            + "    required: str\n"
            + "    token: SecretStr = Field(default='literal-secret')\n"
            + "    hidden: str = Field('hidden-secret', exclude=True)\n"
            + "    generated: str = Field(default_factory=lambda: "
            + f"Path({str(installed_modules / 'factory-called')!r}).write_text('called'))\n"
            + "module = Module(Public, Settings)\n"
        )
        second = installed_modules / "example_b.py"
        second.write_text(
            second.read_text()
            .replace(
                "class Settings(BaseSettings):\n",
                "class Settings(BaseSettings):\n    model_config = {'env_prefix': 'B_'}\n",
            )
            .replace("Settings(suffix='B')", "Settings")
        )
        (installed_modules / "app.py").write_text(
            "import os\n"
            "assert 'B_SUFFIX' not in os.environ\n"
            "assert 'PYTHONPATH' not in os.environ\n"
            "from fastsprout.boot import Boot\n"
            "from fastsprout.interfaces.rest import Rest\n"
            "from example_b import module\n"
            "api = Rest()\napi.include(module)\napp = Boot(api)\n"
        )
        (installed_modules / ".env").write_text("B_SUFFIX=dotenv-secret\n")
        monkeypatch.setenv("B_SUFFIX", "environment-secret")
        monkeypatch.syspath_prepend(str(installed_modules))
        monkeypatch.chdir(installed_modules)

        # when
        result = CliRunner().invoke(
            boot, ["boot", "settings", "--application", "app:app"]
        )

        # then
        assert result.exit_code == 0, result.output
        dotenv = (installed_modules / ".env.example").read_text()
        reference = (
            installed_modules / "docs/generated/configuration.md"
        ).read_text()
        for contents in (dotenv, reference):
            assert "example-a" in contents and "example-b" in contents
            assert "A_REQUIRED" in contents and "B_SUFFIX" in contents
            assert "<computed at runtime>" in contents
            assert "literal-secret" not in contents
            assert "hidden-secret" not in contents
            assert "A_HIDDEN" not in contents
            assert "dotenv-secret" not in contents
            assert "environment-secret" not in contents
        assert not (installed_modules / "factory-called").exists()

    def test_conflicting_names_fail_without_overwriting_files(
        self, installed_modules: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        (installed_modules / "collision_app.py").write_text(
            "from pydantic_settings import BaseSettings\n"
            "from fastsprout.boot import Boot\n"
            "from fastsprout.interfaces.rest import Rest\n"
            "from fastsprout.modular import Module\n"
            "class First(BaseSettings):\n    shared: int = 1\n"
            "class Second(BaseSettings):\n    shared: int = 2\n"
            "api = Rest()\n"
            "api.include(Module.from_namespace('first', First), Module.from_namespace('second', Second))\n"
            "modes = {'broken': Boot(api)}\n"
        )
        existing = installed_modules / ".env.example"
        existing.write_text("keep this\n")
        monkeypatch.chdir(installed_modules)

        # when
        result = CliRunner().invoke(
            boot,
            [
                "boot",
                "settings",
                "--application",
                "collision_app:modes",
                "--mode",
                "broken",
            ],
        )

        # then
        assert result.exit_code != 0
        assert "SHARED" in result.output
        assert "first.shared" in result.output
        assert "second.shared" in result.output
        assert existing.read_text() == "keep this\n"
        assert not (
            installed_modules / "docs/generated/configuration.md"
        ).exists()

        (installed_modules / "first.py").write_text("")
        (installed_modules / "second.py").write_text("")
        api = installed_modules / "docs/generated/api.md"
        api.parent.mkdir(parents=True)
        api.write_text("existing API\n")
        configuration = api.with_name("configuration.md")
        configuration.write_text("existing settings\n")
        result = CliRunner().invoke(
            boot,
            [
                "boot",
                "docs",
                "--application",
                "collision_app:modes",
                "--mode",
                "broken",
            ],
        )
        assert result.exit_code != 0
        assert "SHARED" in result.output
        assert api.read_text() == "existing API\n"
        assert configuration.read_text() == "existing settings\n"
        assert existing.read_text() == "keep this\n"

    def test_application_is_required(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        monkeypatch.delenv("FASTSPROUT_BOOT_APPLICATION", raising=False)

        # when
        result = CliRunner().invoke(boot, ["boot", "settings"])

        # then
        assert result.exit_code != 0
        assert "application" in result.output

    @pytest.mark.parametrize(
        ("payload", "message"),
        [
            ('["only one"]', "Invalid settings export output"),
            ("{", "Cannot read export output"),
            (None, "Cannot read export output"),
        ],
    )
    def test_invalid_worker_output_is_rejected(
        self,
        payload: str | None,
        message: str,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # given
        def malformed(
            command: list[str], **_kwargs: object
        ) -> subprocess.CompletedProcess[str]:
            if payload is not None:
                Path(command[5]).write_text(payload)
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

        monkeypatch.setattr(subprocess, "run", malformed)
        monkeypatch.chdir(tmp_path)

        # when
        result = CliRunner().invoke(
            boot, ["boot", "settings", "--application", "unused:app"]
        )

        # then
        assert result.exit_code != 0
        assert message in result.output
        assert not (tmp_path / ".env.example").exists()

    def test_windows_worker_keeps_system_root(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        (tmp_path / "empty_app.py").write_text(
            "from fastsprout.boot import Boot\napp = Boot()\n"
        )
        monkeypatch.syspath_prepend(str(tmp_path))
        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(sys, "platform", "win32")
        monkeypatch.setenv("SystemRoot", "test-root")

        # when
        result = CliRunner().invoke(
            boot, ["boot", "settings", "--application", "empty_app:app"]
        )

        # then
        assert result.exit_code == 0, result.output
        assert (tmp_path / ".env.example").read_text() == ""
