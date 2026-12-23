"""Run a REST interface under Gunicorn workers."""

import os
import sys
from collections.abc import Callable
from typing import ClassVar

from pydantic_settings import BaseSettings, SettingsConfigDict

from fastsprout.core import FastSproutError, PositiveInt, ValidationError
from fastsprout.interfaces.rest import FastAPI, Rest

from .implementation import Boot
from .startup import StartupSettings, current_startup, select_mode

__all__ = ["RestBoot", "RestServerSettings", "create_app"]


class RestServerSettings(BaseSettings):
    """Gunicorn settings independent of module settings."""

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="FASTSPROUT_REST_"
    )

    bind: str = "127.0.0.1:8000"
    workers: PositiveInt = 1


class RestBoot(Boot):
    """Run one REST interface in independently activated Gunicorn workers."""

    def __init__(
        self,
        api: Rest,
        *,
        settings: RestServerSettings | None = None,
        before_start: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(api)
        self.api = api
        self.settings = settings
        self.before_start = before_start

    async def run(self) -> None:
        """Run the optional preparation once and start Gunicorn."""
        startup = current_startup.get()
        if startup is None:
            raise FastSproutError(
                "RestBoot must be started through fastsprout boot run"
            )
        try:
            settings = (
                self.settings
                if self.settings is not None
                else RestServerSettings()
            )
        except ValidationError as error:
            fields = ", ".join(str(item["loc"][0]) for item in error.errors())
            raise FastSproutError(
                f"Invalid REST server settings: {fields}"
            ) from error
        if self.before_start is not None:
            self.before_start()
        environment = os.environ.copy()
        environment["FASTSPROUT_BOOT_APPLICATION"] = startup.application
        if startup.mode is None:
            environment.pop("FASTSPROUT_BOOT_MODE", None)
        else:
            environment["FASTSPROUT_BOOT_MODE"] = startup.mode
        os.execvpe(
            sys.executable,
            [
                sys.executable,
                "-m",
                "gunicorn",
                "--worker-class",
                "asgi",
                "--asgi-lifespan",
                "on",
                "--bind",
                settings.bind,
                "--workers",
                str(settings.workers),
                "fastsprout.boot.server:create_app()",
            ],
            environment,
        )


def create_app() -> FastAPI:
    """Create the selected application in a Gunicorn worker."""
    options: dict[str, str] = {}
    selected = select_mode(StartupSettings(**options))
    if not isinstance(selected, RestBoot):
        raise FastSproutError("Selected Boot mode is not a RestBoot")
    return selected.api.asgi(selected)
