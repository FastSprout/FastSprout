"""CLI startup configuration."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from fastsprout.boot.cli import boot

runner = CliRunner()


class TestRunCommand:
    def test_selects_configured_mode_from_environment(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        monkeypatch.setenv(
            "FASTSPROUT_BOOT_APPLICATION", "examples.boot.modes:modes"
        )
        monkeypatch.setenv("FASTSPROUT_BOOT_MODE", "console")

        # when
        result = runner.invoke(boot, ["boot", "run"])

        # then
        assert result.exit_code == 0, result.output
        assert "price: amount=12" in result.output

    @pytest.mark.parametrize(
        ("application", "mode", "message"),
        [
            ("invalid", "console", "module:attribute"),
            ("missing:modes", "console", "was not found"),
            ("examples.boot.modes:missing", "console", "was not found"),
            ("examples.boot.modes:console", "console", "dictionary"),
            ("examples.boot.modes:modes", "missing", "Boot mode"),
        ],
    )
    def test_invalid_configuration(
        self, application: str, mode: str, message: str
    ) -> None:
        # given
        arguments = [
            "boot",
            "run",
            "--application",
            application,
            "--mode",
            mode,
        ]

        # when
        result = runner.invoke(boot, arguments)

        # then
        assert result.exit_code != 0
        assert message in result.output

    def test_application_import_failure_is_preserved(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        (tmp_path / "broken_application.py").write_text(
            "import missing_application_dependency\n"
        )
        monkeypatch.syspath_prepend(str(tmp_path))

        # when
        result = runner.invoke(
            boot,
            [
                "boot",
                "run",
                "--application",
                "broken_application:modes",
                "--mode",
                "example",
            ],
        )

        # then
        assert isinstance(result.exception, ModuleNotFoundError)
        assert result.exception.name == "missing_application_dependency"
