"""Settings metadata needed for environment-name validation."""

from collections.abc import Sequence
from typing import Protocol

__all__ = ["ExportFieldable", "ExportSettingsable"]


class ExportFieldable(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def env_names(self) -> Sequence[str]: ...


class ExportSettingsable(Protocol):
    @property
    def case_sensitive(self) -> bool: ...

    @property
    def env_accessible(self) -> bool: ...

    @property
    def fields(self) -> Sequence[ExportFieldable]: ...

    @property
    def child_settings(self) -> Sequence["ExportSettingsable"]: ...
