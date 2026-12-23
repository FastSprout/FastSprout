"""Derive project and CI Python versions from package compatibility metadata."""

import sys
from importlib.metadata import metadata, version
from pathlib import Path

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version
from pydantic import AliasChoices, Field, field_validator

from fastsprout.core import FastSproutError, dataclass

from .metadata import PackageMetadata

__all__ = ["FrameworkMetadata", "PythonTarget"]


class FrameworkMetadata(PackageMetadata):
    name: str = "fastsprout"
    requires_python: str = Field(alias="requires-python")
    classifiers: tuple[str, ...]
    extras: frozenset[str] = Field(
        default_factory=frozenset,
        validation_alias=AliasChoices("extras", "optional-dependencies"),
    )

    @field_validator("extras", mode="before")
    @classmethod
    def extra_names(
        cls, value: dict[str, list[str]] | list[str] | frozenset[str]
    ) -> frozenset[str]:
        return frozenset(value)

    @classmethod
    def load(cls, source: Path | None) -> "FrameworkMetadata":
        installed = metadata("fastsprout")
        if source is None:
            return cls.model_validate(
                {
                    "version": version("fastsprout"),
                    "requires-python": installed["Requires-Python"],
                    "classifiers": installed.get_all("Classifier", []),
                    "extras": installed.get_all("Provides-Extra", []),
                }
            )
        result = super().load(source)
        if result.name != "fastsprout":
            raise FastSproutError(
                "The FastSprout source must be the fastsprout project"
            )
        return result


@dataclass(frozen=True, kw_only=True)
class PythonTarget:
    requires_python: str
    versions: tuple[str, ...]
    default: str

    @classmethod
    def resolve(
        cls, requested: str | None, framework: FrameworkMetadata
    ) -> "PythonTarget":
        supported = SpecifierSet(framework.requires_python)
        selected = supported & cls.specifier(requested)
        if selected.is_unsatisfiable():
            raise FastSproutError(
                f"Python {requested} is incompatible with FastSprout {framework.version} ({framework.requires_python})"
            )
        minors = tuple(
            classifier.removeprefix("Programming Language :: Python :: ")
            for classifier in framework.classifiers
            if classifier.startswith("Programming Language :: Python :: 3.")
        )
        versions = tuple(
            minor
            for minor in minors
            if not selected.is_disjoint(SpecifierSet(f"=={minor}.*"))
        )
        if not versions:
            raise FastSproutError(
                "No declared FastSprout Python version matches this project"
            )
        current = f"{sys.version_info.major}.{sys.version_info.minor}"
        default = current if current in versions else versions[0]
        return cls(
            requires_python=str(selected.to_range().to_specifier_set()),
            versions=versions,
            default=default,
        )

    @staticmethod
    def specifier(requested: str | None) -> SpecifierSet:
        if requested is None:
            return SpecifierSet()
        try:
            release = Version(requested)
        except InvalidVersion:
            try:
                return SpecifierSet(requested)
            except InvalidSpecifier as error:
                raise FastSproutError(
                    f"Invalid Python requirement: {requested}"
                ) from error
        suffix = (
            ""
            if release.is_prerelease or release.is_postrelease or release.local
            else ".*"
        )
        return SpecifierSet(f"=={release}{suffix}")
