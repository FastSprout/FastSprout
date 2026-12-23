"""Exercise the isolated module reference command."""

import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from fastsprout.boot.cli import boot
from fastsprout.core import FastSproutError


class TestDocumentationExportCLI:
    def test_selected_modules_and_services(
        self, installed_modules: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        source = installed_modules / "example_a.py"
        source.write_text(
            source.read_text()
            + "\nfrom typing import Protocol\n"
            + "class Pricingable(Protocol):\n    async def price(self) -> int: ...\n"
            + "Public.__annotations__ = {'pricing': Pricingable}\n"
            + "__all__ = ['Public', 'Pricingable']\n"
        )
        (installed_modules / "docs_app.py").write_text(
            "import os\nassert 'PRIVATE_TOKEN' not in os.environ\n"
            "from fastsprout.boot import Boot\n"
            "from fastsprout.interfaces.rest import Rest\n"
            "from example_b import module\n"
            "api = Rest()\napi.include(module)\napp = Boot(api)\n"
        )
        authored = installed_modules / "docs/guide.md"
        authored.parent.mkdir()
        authored.write_text("Keep this\n")
        dotenv = installed_modules / ".env.example"
        dotenv.write_text("Keep this environment example\n")
        monkeypatch.setenv("PRIVATE_TOKEN", "secret")
        monkeypatch.chdir(installed_modules)
        runner = CliRunner()

        result = runner.invoke(
            boot, ["boot", "docs", "--application", "docs_app:app"]
        )

        assert result.exit_code == 0, result.output
        generated = installed_modules / "docs/generated/api.md"
        reference = generated.read_text()
        assert "::: example_a.Pricingable" in reference
        assert "::: example_b.Public" in reference
        assert "[Module settings](configuration.md)" in reference
        assert "`example-b` -> `example-a`" in reference
        assert "Namespace imports are not analyzed" in reference
        assert "```mermaid" not in reference
        assert "secret" not in reference
        settings_reference = generated.parent / "configuration.md"
        assert "example-b" in settings_reference.read_text()
        assert "SUFFIX" in settings_reference.read_text()
        assert dotenv.read_text() == "Keep this environment example\n"
        assert authored.read_text() == "Keep this\n"
        skill = installed_modules / ".agents/skills/fastsprout-project/SKILL.md"
        instructions = skill.read_text()
        assert "docs/generated/" in instructions
        assert "fastsprout boot graph" in instructions
        assert "example_a" not in instructions
        assert "example_b" not in instructions
        graph = runner.invoke(
            boot, ["boot", "graph", "--application", "docs_app:app"]
        )
        assert graph.exit_code == 0, graph.output
        assert (
            '"distribution:example-b" -> "distribution:example-a"'
            in graph.output
        )

        result = runner.invoke(
            boot,
            ["boot", "docs", "--application", "docs_app:app", "--no-services"],
        )
        assert result.exit_code == 0, result.output
        assert "::: example_a.Pricingable" not in generated.read_text()
        assert "::: example_a.Public" in generated.read_text()
        assert authored.read_text() == "Keep this\n"
        assert skill.read_text() == instructions
        assert dotenv.read_text() == "Keep this environment example\n"

        result = runner.invoke(
            boot, ["boot", "docs", "--application", "docs_app:app", "--graph"]
        )
        assert result.exit_code == 0, result.output
        diagram = generated.read_text()
        assert "```mermaid\nflowchart TD\n" in diagram
        assert 'n0["example-a"]' in diagram
        assert 'n1["example-b"]' in diagram
        assert "n1 --> n0" in diagram

        (installed_modules / "docs_app.py").write_text(
            "from fastsprout.boot import Boot\napp = Boot()\n"
        )
        result = runner.invoke(
            boot, ["boot", "docs", "--application", "docs_app:app", "--graph"]
        )
        assert result.exit_code == 0, result.output
        assert "example_a" not in generated.read_text()
        assert "example-b" not in settings_reference.read_text()
        assert "No modules selected." in generated.read_text()
        assert skill.read_text() == instructions
        graph = runner.invoke(
            boot, ["boot", "graph", "--application", "docs_app:app"]
        )
        assert graph.exit_code == 0, graph.output
        assert "example-a" not in graph.output

        (installed_modules / "docs_app.py").write_text(
            "from fastsprout.boot import Boot\n"
            "from fastsprout.interfaces.rest import Rest\n"
            "from example_b import module\n"
            "api = Rest()\napi.include(module)\napp = Boot(api)\n"
        )
        skill.write_text("User instructions\n")
        result = runner.invoke(
            boot, ["boot", "docs", "--application", "docs_app:app"]
        )
        assert result.exit_code == 0, result.output
        assert "::: example_b.Public" in generated.read_text()
        graph = runner.invoke(
            boot, ["boot", "graph", "--application", "docs_app:app"]
        )
        assert graph.exit_code == 0, graph.output
        assert (
            '"distribution:example-b" -> "distribution:example-a"'
            in graph.output
        )
        assert skill.read_text() == "User instructions\n"

    def test_invalid_export_does_not_overwrite_reference(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def malformed(
            command: list[str], **_kwargs: object
        ) -> subprocess.CompletedProcess[str]:
            Path(command[5]).write_text("[]")
            return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

        generated = tmp_path / "docs/generated/api.md"
        generated.parent.mkdir(parents=True)
        generated.write_text("Keep this\n")
        settings_reference = generated.parent / "configuration.md"
        settings_reference.write_text("Keep settings\n")
        monkeypatch.setattr(subprocess, "run", malformed)
        monkeypatch.chdir(tmp_path)

        result = CliRunner().invoke(
            boot, ["boot", "docs", "--application", "unused:app"]
        )

        assert result.exit_code != 0
        assert "Invalid documentation export output" in result.output
        assert generated.read_text() == "Keep this\n"
        assert settings_reference.read_text() == "Keep settings\n"

    @pytest.mark.parametrize("operation", ["docs", "unknown"])
    def test_worker_operation(
        self, operation: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / "worker_app.py").write_text(
            "from fastsprout.boot import Boot\napp = Boot()\n"
        )
        monkeypatch.syspath_prepend(str(tmp_path))
        monkeypatch.setattr(sys, "path", sys.path.copy())
        output = tmp_path / "result.json"
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "worker",
                "worker_app:app",
                "",
                str(output),
                json.dumps([str(tmp_path)]),
                operation,
                "true",
                "false",
            ],
        )

        if operation == "unknown":
            with pytest.raises(FastSproutError, match="Unknown project export"):
                runpy.run_module(
                    "fastsprout.boot.implementation.export_worker",
                    run_name="__main__",
                )
        else:
            runpy.run_module(
                "fastsprout.boot.implementation.export_worker",
                run_name="__main__",
            )
            assert json.loads(output.read_text()) == [
                "# Module API\n\n## Configuration\n\n[Module settings](configuration.md)\n"
                "\n## Module dependencies\n\n"
                "Declared module dependencies (consumer -> provider):\n\n"
                "No declared dependencies found.\n\n"
                "Namespace imports are not analyzed.\n",
                {},
                "# Configuration\n",
            ]
