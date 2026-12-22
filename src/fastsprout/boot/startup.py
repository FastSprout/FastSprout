"""Load a project's named Boot configurations for the command line."""

from contextvars import ContextVar
from importlib import import_module
from typing import ClassVar

from pydantic_settings import BaseSettings, SettingsConfigDict

from fastsprout.core import FastSproutError

from .implementation import Boot

__all__ = ["StartupSettings", "current_startup", "select_mode"]


class StartupSettings(BaseSettings):
    """Select an application declaration and an execution mode."""

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="FASTSPROUT_BOOT_"
    )

    application: str
    mode: str | None = None


current_startup: ContextVar[StartupSettings | None] = ContextVar(
    "fastsprout_boot_startup", default=None
)


def load_application(application: str) -> object:
    """Load a project declaration without hiding its import failures."""
    module_name, separator, attribute = application.partition(":")
    if not separator or not module_name or not attribute:
        raise FastSproutError(
            "Application must use the format module:attribute"
        )
    try:
        module = import_module(module_name)  # pylint: disable=lazy-import
    except ModuleNotFoundError as error:
        if error.name != module_name and not module_name.startswith(
            f"{error.name}."
        ):
            raise
        raise FastSproutError(
            f"Application module {module_name!r} was not found"
        ) from error
    try:
        modes = getattr(module, attribute)
    except AttributeError as error:
        raise FastSproutError(
            f"Application {application!r} was not found"
        ) from error
    return modes


def select_mode(settings: StartupSettings) -> Boot:
    """Select a Boot declared in an importable Python module."""
    modes = load_application(settings.application)
    if isinstance(modes, Boot):
        if settings.mode is not None:
            raise FastSproutError(
                "A direct Boot declaration does not use a mode"
            )
        return modes
    if not isinstance(modes, dict) or settings.mode is None:
        raise FastSproutError(
            "Application must declare a Boot or a dictionary with a mode"
        )
    selected = modes.get(settings.mode)
    if not isinstance(selected, Boot):
        raise FastSproutError(f"Boot mode {settings.mode!r} was not found")
    return selected
