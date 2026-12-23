"""Package optional module documentation with the module."""

import tomllib
from pathlib import Path

from .conftest import ModuleCase


def test_module_wheel_documentation(
    project: Path, module_case: ModuleCase
) -> None:
    metadata = tomllib.loads((project / "pyproject.toml").read_text())
    wheel = metadata["tool"]["hatch"]["build"]["targets"]["wheel"]

    if module_case.docs:
        assert wheel["force-include"] == {"docs": f"{module_case.package}/docs"}
        assert (project / "docs/index.md").is_file()
        assert (project / "docs/assets/logo.svg").is_file()
        site = (project / "mkdocs.yml").read_text()
        assert "- privacy:" in site
        assert "name: mermaid" in site
    else:
        assert "force-include" not in wheel
        assert not (project / "docs").exists()
