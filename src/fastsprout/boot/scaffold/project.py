"""Typed inputs for a module's packages, layers and public dependencies."""

import keyword
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version

from fastsprout.core import FastSproutError, dataclass

from .metadata import PackageMetadata

__all__ = ["Layer", "ModuleDependency", "resolve_layers"]


class Layer(StrEnum):
    CORE = "core"
    ACTIONS = "actions"
    DATA = "data"
    DATA_SQL = "data-sql"
    EVENTS = "events"
    EVENTS_RABBIT = "events-rabbit"
    EVENTS_NATS = "events-nats"
    EVENTS_KAFKA = "events-kafka"
    MODULAR = "modular"


def resolve_layers(requested: Sequence[Layer]) -> tuple[Layer, ...]:
    selected = {Layer.CORE, Layer.MODULAR, *requested}
    if Layer.DATA_SQL in selected:
        selected.add(Layer.DATA)
    if selected.intersection(
        {Layer.EVENTS_RABBIT, Layer.EVENTS_NATS, Layer.EVENTS_KAFKA}
    ):
        selected.add(Layer.EVENTS)
    if selected.intersection({Layer.DATA, Layer.EVENTS}):
        selected.add(Layer.ACTIONS)
    return tuple(layer for layer in Layer if layer in selected)


@dataclass(frozen=True, kw_only=True)
class ModuleDependency:
    """A public facade target paired with an ordinary package requirement."""

    facade: str
    requirement: str
    source: Path | None = None

    def __post_init__(self) -> None:
        module, separator, symbol = self.facade.partition(":")
        names = (*module.split("."), symbol)
        if not separator or not module.endswith(".facade"):
            raise FastSproutError(
                "Module facade must use package.facade:FacadeClass"
            )
        if any(
            not name.isidentifier()
            or keyword.iskeyword(name)
            or name.startswith("_")
            for name in names
        ):
            raise FastSproutError(
                "Module facade must contain public Python identifiers"
            )
        try:
            requirement = Requirement(self.requirement)
        except InvalidRequirement as error:
            raise FastSproutError(
                f"Invalid module requirement: {error}"
            ) from error
        if requirement.marker is not None:
            raise FastSproutError(
                "A module facade must be available on every supported Python; use a regular dependency for conditional packages"
            )
        self.validate_source(requirement)

    def validate_source(self, requirement: Requirement) -> None:
        """Local uv overrides bypass version constraints; check their metadata."""
        if self.source is None:
            return
        if not (self.source / "pyproject.toml").is_file():
            raise FastSproutError("Module source must contain pyproject.toml")
        metadata = PackageMetadata.load(self.source)
        if canonicalize_name(metadata.name) != self.distribution:
            raise FastSproutError(
                f"Module source is {metadata.name}, expected {requirement.name}"
            )
        if not requirement.specifier.contains(
            Version(metadata.version), prereleases=True
        ):
            raise FastSproutError(
                f"Module source version {metadata.version} does not satisfy {requirement}"
            )

    @classmethod
    def parse(cls, value: str) -> "ModuleDependency":
        facade, separator, requirement = value.partition("=")
        if not separator:
            raise FastSproutError(
                "Use --module package.facade:FacadeClass=distribution>=version"
            )
        return cls(facade=facade, requirement=requirement)

    @property
    def package(self) -> str:
        return self.facade.partition(":")[0].removesuffix(".facade")

    @property
    def symbol(self) -> str:
        return self.facade.partition(":")[2]

    @property
    def field(self) -> str:
        return self.package.rsplit(".", 1)[-1]

    @property
    def distribution(self) -> str:
        return canonicalize_name(Requirement(self.requirement).name)
