"""Install project guidance without replacing user-authored instructions."""

from importlib.resources import files
from pathlib import Path

__all__ = ["write_skill"]


def write_skill(project: Path) -> None:
    skill = project / ".agents" / "skills" / "fastsprout-project" / "SKILL.md"
    if not skill.exists():
        skill.parent.mkdir(parents=True, exist_ok=True)
        skill.write_text(
            files("fastsprout.boot.implementation")
            .joinpath("project_skill.md")
            .read_text(encoding="utf-8"),
            encoding="utf-8",
        )
