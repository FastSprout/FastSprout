"""Copy installed guides without overwriting authored project files."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from fastsprout.boot.cli import boot


def test_module_guides_follow_installed_packages(
    installed_modules: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    source = installed_modules / "example_a/docs"
    (source / "assets").mkdir(parents=True)
    (source / "index.md").write_text("# Pricing guide\n")
    (source / "assets/logo.svg").write_text("<svg/>\n")
    record = installed_modules / "example_a-1.0.dist-info/RECORD"
    record.write_text(
        "example_a/docs/index.md,,\nexample_a/docs/assets/logo.svg,,\n"
    )
    (installed_modules / "guides_app.py").write_text(
        "from fastsprout.boot import Boot\n"
        "from fastsprout.interfaces.rest import Rest\n"
        "from example_b import module\n"
        "api = Rest()\napi.include(module)\napp = Boot(api)\n"
    )
    monkeypatch.chdir(installed_modules)
    runner = CliRunner()
    command = ["boot", "docs", "--application", "guides_app:app"]

    # when
    result = runner.invoke(boot, command)

    # then
    assert result.exit_code == 0, result.output
    generated = installed_modules / "docs/generated"
    guide = generated / "modules/example-a/index.md"
    assert guide.read_text() == "# Pricing guide\n"
    assert (guide.parent / "assets/logo.svg").read_text() == "<svg/>\n"
    assert (
        "[example-a](modules/example-a/index.md)"
        in (generated / "api.md").read_text()
    )

    authored = guide.parent / "notes.md"
    authored.write_text("My notes\n")
    record.write_text("")
    result = runner.invoke(boot, command)

    assert result.exit_code == 0, result.output
    assert not guide.exists()
    assert not (guide.parent / "assets/logo.svg").exists()
    assert authored.read_text() == "My notes\n"
    assert (
        "[example-a](modules/example-a/index.md)"
        not in (generated / "api.md").read_text()
    )

    # A newly installed guide cannot replace an unrelated file already there.
    (source / "notes.md").write_text("Module notes\n")
    record.write_text("example_a/docs/notes.md,,\n")
    before = (generated / "api.md").read_text()
    result = runner.invoke(boot, command)

    assert result.exit_code != 0
    assert "would overwrite" in result.output
    assert authored.read_text() == "My notes\n"
    assert (generated / "api.md").read_text() == before
