"""Declare a module's public facade and settings."""

from pydantic_settings import BaseSettings

from ..protocols import Facadeable

__all__ = ["Module"]


class Module[F: Facadeable, S: BaseSettings]:
    """Declare a public facade and settings; boot owns activation."""

    def __init__(
        self,
        *,
        facade: type[F],
        settings: type[S],
    ) -> None:
        self.facade = facade
        self.settings = settings

    def __help__(self) -> str:
        """Read the declared public contract without activating the module."""
        return self.facade.__help__()
