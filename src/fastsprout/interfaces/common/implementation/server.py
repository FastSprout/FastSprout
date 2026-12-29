"""Start the Network worker process."""

from __future__ import annotations

import os
import sys
from typing import ClassVar

from pydantic_settings import BaseSettings, SettingsConfigDict

from fastsprout.core import FastSproutError, PositiveInt, ValidationError

__all__ = ["NetworkSettings", "server_settings", "start_gunicorn"]


class NetworkSettings(BaseSettings):
    """Gunicorn settings independent of module settings."""

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="FASTSPROUT_REST_"
    )

    bind: str = "127.0.0.1:8000"
    workers: PositiveInt = 1


def server_settings() -> NetworkSettings:
    try:
        return NetworkSettings()
    except ValidationError as error:
        fields = ", ".join(str(item["loc"][0]) for item in error.errors())
        raise FastSproutError(
            f"Invalid Network server settings: {fields}"
        ) from error


def start_gunicorn(
    settings: NetworkSettings, factory: str, environment: dict[str, str]
) -> None:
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
            factory,
        ],
        environment,
    )
