"""Connection settings for an S3 bucket."""

from typing import Annotated

from pydantic_settings import (
    BaseSettings,
    EnvSettingsSource,
    PydanticBaseSettingsSource,
)

from fastsprout.core import AnyHttpUrl, PydanticField

__all__ = ["S3Settings"]


class S3Settings(BaseSettings):
    """Use explicit values unless a nonempty environment prefix is configured."""

    bucket: Annotated[str, PydanticField(min_length=1)]
    region: str | None = None
    endpoint: AnyHttpUrl | None = None

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        sources = (dotenv_settings, file_secret_settings)
        if (
            isinstance(env_settings, EnvSettingsSource)
            and env_settings.env_prefix
        ):
            return init_settings, env_settings, *sources
        return init_settings, *sources
