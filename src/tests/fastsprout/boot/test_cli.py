"""CLI naming, destinations and error reporting."""

import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from packaging.specifiers import SpecifierSet
from typer.testing import CliRunner

from fastsprout.boot.cli import boot

runner = CliRunner()


class TestLayerCommands:
    @pytest.mark.parametrize("layer", ["boot", "modular"])
    def test_layer_help(self, layer: str) -> None:
        # given
        arguments = [layer, "--help"]

        # when
        result = runner.invoke(boot, arguments)

        # then
        assert result.exit_code == 0, result.output
        assert f"fastsprout {layer}" in result.output

    def test_modular_namespace(self) -> None:
        # given
        arguments = ["modular"]

        # when
        result = runner.invoke(boot, arguments)

        # then
        assert result.exit_code == 0, result.output
        assert "Modular layer" in result.output

    def test_generator_belongs_to_boot(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        monkeypatch.chdir(tmp_path)

        # when
        result = runner.invoke(boot, ["modular", "new", "inventory"])

        # then
        assert result.exit_code == 2
        assert not (tmp_path / "inventory").exists()


class TestModuleCommand:
    def test_default_destination(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        monkeypatch.chdir(tmp_path)

        # when
        result = runner.invoke(boot, ["boot", "new", "inventory", "--no-lock"])

        # then
        assert result.exit_code == 0, result.output
        assert (
            tmp_path / "inventory/src/inventory/facade/__init__.py"
        ).is_file()
        assert (tmp_path / "inventory/.git/hooks/pre-commit").is_file()
        assert not (tmp_path / "inventory/src/inventory/boot.py").exists()

    def test_generation_error(self, tmp_path: Path) -> None:
        # given
        sentinel = tmp_path / "README.md"
        sentinel.write_text("Existing project")
        arguments = [
            "boot",
            "new",
            "inventory",
            "--destination",
            str(tmp_path),
        ]

        # when
        result = runner.invoke(boot, arguments)

        # then
        assert result.exit_code == 2
        assert "Destination already exists" in result.output
        assert sentinel.read_text() == "Existing project"

    def test_custom_options(self, tmp_path: Path) -> None:
        # given
        destination = tmp_path / "module"
        source = Path(__file__).resolve().parents[4]

        # when
        result = runner.invoke(
            boot,
            [
                "boot",
                "new",
                "inventory",
                "--destination",
                str(destination),
                "--distribution",
                "acme-inventory",
                "--docs",
                "--standalone",
                "--layer",
                "core",
                "--no-lock",
                "--fastsprout-source",
                str(source),
            ],
        )

        # then
        assert result.exit_code == 0, result.output
        metadata = tomllib.loads((destination / "pyproject.toml").read_text())
        assert metadata["project"]["name"] == "acme-inventory"
        assert (
            destination
            / metadata["tool"]["uv"]["sources"]["fastsprout"]["path"]
        ).resolve() == source
        assert metadata["project"]["scripts"] == {
            "acme-inventory": "inventory.boot:boot.launch"
        }
        assert (destination / "src/inventory/boot.py").is_file()
        assert "docs" in metadata["dependency-groups"]
        assert (destination / "mkdocs.yml").is_file()
        assert not (destination / "docs/configuration.md").exists()

    def test_console_entrypoint(self) -> None:
        # given
        arguments = [
            str(Path(sys.executable).with_name("fastsprout")),
            "boot",
            "new",
            "--help",
        ]

        # when
        result = subprocess.run(
            arguments, capture_output=True, text=True, check=False, timeout=15
        )

        # then
        assert result.returncode == 0, result.stderr
        assert "fastsprout boot new" in result.stdout
        assert "--docs" in result.stdout
        assert "--destination" in result.stdout

    def test_layer_and_module_options(self, tmp_path: Path) -> None:
        # given
        provider = tmp_path / "provider"
        provider.mkdir()
        (provider / "pyproject.toml").write_text(
            '[project]\nname="acme-orders"\nversion="1.0.0"\n'
            'requires-python=">=3.13"\n'
        )
        destination = tmp_path / "consumer"

        # when
        result = runner.invoke(
            boot,
            [
                "boot",
                "new",
                "billing",
                "--no-lock",
                "--destination",
                str(destination),
                "--python",
                "3.13",
                "--layer",
                "data-sql",
                "--layer",
                "events-nats",
                "--module",
                "orders.facade:OrdersFacade=acme-orders>=1,<2",
                "--module-source",
                f"acme_orders={provider}",
                "--dependency",
                "typing-extensions>=4.14",
                "--runtime-dependency",
                "httpx>=0.28",
            ],
        )

        # then
        assert result.exit_code == 0, result.output
        metadata = tomllib.loads((destination / "pyproject.toml").read_text())
        runtime = metadata["project"]["optional-dependencies"]["runtime"]
        base = metadata["project"]["dependencies"]
        assert not any("acme-orders" in requirement for requirement in runtime)
        assert "acme-orders<2,>=1" in base
        assert "typing-extensions>=4.14" in base
        assert "httpx>=0.28" not in base
        assert "httpx>=0.28" in runtime
        assert (destination / "src/billing/data/entities.py").exists()
        assert (destination / "src/billing/events/quoted.py").exists()
        python = SpecifierSet(
            (destination / ".python-version").read_text().strip()
        )
        assert "3.13" in python
        assert "3.12" not in python
        assert "3.14" not in python
        assert (
            'PYTHON_VERSION: ["3.13"]'
            in (destination / ".gitlab-ci.yml").read_text()
        )
        assert (
            'python: ["3.13"]'
            in (destination / ".github/workflows/ci.yml").read_text()
        )

    @pytest.mark.parametrize(
        "options",
        [
            [
                "--module",
                "orders.facade:OrdersFacade=orders",
                "--module",
                "orders.facade:OrdersFacade=orders",
            ],
            ["--module-source", "unknown=somewhere"],
            ["--python", "3.11"],
            ["--distribution", "FastSprout"],
            ["--distribution", "bad name"],
        ],
    )
    def test_invalid_selection(
        self, tmp_path: Path, options: list[str]
    ) -> None:
        # given
        destination = tmp_path / "invalid"

        # when
        result = runner.invoke(
            boot,
            [
                "boot",
                "new",
                "example",
                "--no-lock",
                "--destination",
                str(destination),
                *options,
            ],
        )

        # then
        assert result.exit_code == 2, result.output
        assert not destination.exists()

    @pytest.mark.parametrize(
        ("metadata", "error"),
        [
            (
                '[project]\nname="acme-orders"\nversion="1"\n'
                'requires-python=">=3.13.5"\n',
                "requires Python >=3.13.5",
            ),
            ("[tool.uv]\n", "must declare [project]"),
        ],
    )
    def test_incompatible_local_metadata(
        self, tmp_path: Path, metadata: str, error: str
    ) -> None:
        # given
        (tmp_path / "pyproject.toml").write_text(metadata)
        destination = tmp_path / "consumer"

        # when
        result = runner.invoke(
            boot,
            [
                "boot",
                "new",
                "billing",
                "--no-lock",
                "--no-git",
                "--destination",
                str(destination),
                "--python",
                "3.13",
                "--module",
                "orders.facade:OrdersFacade=acme-orders>=1",
                "--module-source",
                f"acme-orders={tmp_path}",
            ],
        )

        # then
        assert result.exit_code == 2, result.output
        assert error in " ".join(result.output.replace("\u2502", "").split())
        assert not destination.exists()
