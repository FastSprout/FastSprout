"""Module configuration; application bootstrap creates the settings instance."""

from decimal import Decimal
from typing import ClassVar

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

__all__ = ["ServiceASettings"]


class ServiceASettings(BaseSettings):
    """Read SERVICE_A_* environment variables with validation."""

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="SERVICE_A_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    unit_price: Decimal = Field(
        default=Decimal("12.50"), gt=0, description="Price per item."
    )
    max_quantity: int = Field(
        default=100, gt=0, description="Maximum quantity per pricing request."
    )
