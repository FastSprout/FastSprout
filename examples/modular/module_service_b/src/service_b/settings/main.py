"""Module configuration; application bootstrap creates the settings instance."""

from decimal import Decimal
from typing import ClassVar

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

__all__ = ["ServiceBSettings"]


class ServiceBSettings(BaseSettings):
    """Read SERVICE_B_* environment variables with validation."""

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="SERVICE_B_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    timeout_seconds: float = Field(
        default=10.0,
        gt=0,
        le=300,
        description="Maximum time allowed for an operation, in seconds.",
    )

    max_total: Decimal = Field(
        default=Decimal("1000.00"),
        gt=0,
        description="Maximum total accepted for a quote.",
    )
