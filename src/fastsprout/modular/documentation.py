"""Optional MkDocs integration with pydantic-settings-export."""

import os
import subprocess
import sys
from pathlib import Path

from mkdocs.config.base import Config
from mkdocs.config.defaults import MkDocsConfig
from mkdocs.plugins import BasePlugin

from fastsprout.core import FastSproutError

__all__ = ["SettingsExportPlugin"]


class SettingsExportConfig(Config):
    """Exporter options live in pyproject.toml, not the MkDocs plugin config."""


class SettingsExportPlugin(BasePlugin[SettingsExportConfig]):
    """Regenerate settings references from the project's exporter configuration."""

    def on_pre_build(self, *, config: MkDocsConfig) -> None:
        if not config.config_file_path:
            raise FastSproutError(
                "Settings export requires a MkDocs configuration file"
            )
        project = Path(config.config_file_path).resolve().parent
        # Default factories evaluated by the exporter must not see runtime settings.
        environment: dict[str, str] = {}
        if sys.platform == "win32" and (system_root := os.getenv("SystemRoot")):
            environment["SystemRoot"] = system_root
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pydantic_settings_export.cli",
                "--project-dir",
                str(project),
                "--config-file",
                str(project / "pyproject.toml"),
                "--venv",
                "",
            ],
            cwd=project,
            env=environment,
            check=True,
        )
