"""Settings documentation uses defaults independently of runtime values."""

import subprocess
import sys
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from fastsprout.core import FastSproutError


@pytest.mark.skipif(
    find_spec("mkdocs") is None
    or find_spec("pydantic_settings_export") is None,
    reason="Optional settings documentation dependencies are unavailable",
)
class TestSettingsDocumentation:
    def test_build_ignores_runtime_values(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        sentinel = "runtime-secret-used-only-in-test"
        fallback = "https://example.invalid"
        monkeypatch.setenv("FASTSPROUT_DOCS_TEST_VALUE", sentinel)
        (tmp_path / "settings.py").write_text(
            "import os\n"
            "from pydantic import Field\n"
            "from pydantic_settings import BaseSettings\n"
            "class DemoSettings(BaseSettings):\n"
            f"    endpoint: str = Field(default_factory=lambda: os.getenv("
            f"'FASTSPROUT_DOCS_TEST_VALUE', {fallback!r}))\n"
        )
        (tmp_path / "pyproject.toml").write_text(
            "[tool.pydantic_settings_export]\n"
            'default_settings = ["settings:DemoSettings"]\n'
            "[[tool.pydantic_settings_export.generators.markdown]]\n"
            'paths = ["docs/configuration.md"]\n'
            "[[tool.pydantic_settings_export.generators.dotenv]]\n"
            'paths = [".env.example"]\n'
            'mode = "all"\n'
        )
        (tmp_path / "mkdocs.yml").write_text(
            "site_name: Test settings export\n"
            "plugins: [fastsprout-settings]\n"
            "nav:\n  - Settings: configuration.md\n"
        )
        (tmp_path / "docs").mkdir()

        # when
        built = subprocess.run(
            [sys.executable, "-m", "mkdocs", "build", "--strict"],
            cwd=tmp_path,
            capture_output=True,
            check=False,
            text=True,
        )

        # then
        assert built.returncode == 0, built.stdout + built.stderr
        for path in (
            "docs/configuration.md",
            ".env.example",
            "site/configuration/index.html",
        ):
            content = (tmp_path / path).read_text()
            assert fallback in content
            assert sentinel not in content

    def test_requires_project_location(self) -> None:
        # given
        docs = import_module("fastsprout.modular.documentation")
        plugin = docs.SettingsExportPlugin()

        # when
        with pytest.raises(
            FastSproutError, match="requires a MkDocs configuration file"
        ):
            plugin.on_pre_build(config=SimpleNamespace(config_file_path=None))

    def test_windows_preserves_system_root_only(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        docs = import_module("fastsprout.modular.documentation")
        launch = Mock()
        monkeypatch.setattr(docs, "subprocess", SimpleNamespace(run=launch))
        monkeypatch.setattr(
            docs,
            "sys",
            SimpleNamespace(platform="win32", executable=sys.executable),
        )
        monkeypatch.setenv("SystemRoot", "C:/Windows")
        monkeypatch.setenv("FASTSPROUT_DOCS_TEST_VALUE", "not-for-export")

        # when
        docs.SettingsExportPlugin().on_pre_build(
            config=SimpleNamespace(
                config_file_path=str(tmp_path / "mkdocs.yml")
            )
        )

        # then
        assert launch.call_args.kwargs["env"] == {"SystemRoot": "C:/Windows"}
