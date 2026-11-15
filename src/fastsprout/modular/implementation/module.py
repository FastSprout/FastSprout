"""Declare a module's public facade and settings."""

from collections.abc import Callable
from typing import Generic

from pydantic_settings import BaseSettings
from typing_extensions import TypeVar

from fastsprout.core import DependencyInjector

from ..protocols import Facadeable

__all__ = ["Module"]

FacadeT = TypeVar("FacadeT", bound=Facadeable)
SettingsT = TypeVar("SettingsT", bound=BaseSettings, default=BaseSettings)


class Module(Generic[FacadeT, SettingsT]):
    """Declare a public facade and settings; boot owns activation."""

    def __init__(
        self,
        facade: type[FacadeT],
        settings: SettingsT | None = None,
        *,
        configure: Callable[[DependencyInjector], None] | None = None,
    ) -> None:
        self.facade = facade
        self.settings = settings
        self.configure = configure

    def __help__(self) -> str:
        """Read the declared public contract without activating the module."""
        return self.facade.__help__()
