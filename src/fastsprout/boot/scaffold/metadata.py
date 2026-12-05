"""Read static package identity from a project's standard metadata."""

import tomllib
from pathlib import Path
from typing import Self

from pydantic import BaseModel, Field

from fastsprout.core import FastSproutError

__all__ = ["PackageMetadata"]


class PackageMetadata(BaseModel):
    """The distribution identity shared by framework and module projects."""

    name: str
    version: str
    requires_python: str = Field("", alias="requires-python")

    @classmethod
    def load(cls, source: Path) -> Self:
        manifest = source / "pyproject.toml"
        with manifest.open("rb") as stream:
            project = tomllib.load(stream).get("project")
        if project is None:
            raise FastSproutError(f"{manifest} must declare [project]")
        return cls.model_validate(project)
