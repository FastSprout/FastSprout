"""Module settings declared as a class are loaded at activation."""

from pathlib import Path
from traceback import format_exception
from typing import ClassVar

import pytest
from pydantic import AliasChoices, AliasPath, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict, SettingsError

from fastsprout.actions import action
from fastsprout.core import Depends, FastSproutError
from fastsprout.modular import Facade, Module


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FASTSPROUT_TEST_MODULE_")
    label: str


@action
class PricesService:
    def __init__(self, settings: Settings = Depends()) -> None:
        self.settings = settings

    @action
    async def read(self, settings: Settings = Depends()) -> None:
        assert settings is self.settings


class Catalog(Facade):
    prices: PricesService


async def test_settings_class_is_loaded_at_each_activation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    monkeypatch.delenv("FASTSPROUT_TEST_MODULE_LABEL", raising=False)
    module = Module(Catalog, Settings)
    monkeypatch.setenv("FASTSPROUT_TEST_MODULE_LABEL", "first")

    # when
    async with module as catalog:
        await catalog.prices.read()
        first = catalog.prices.settings
    monkeypatch.setenv("FASTSPROUT_TEST_MODULE_LABEL", "second")
    async with module as catalog:
        await catalog.prices.read()
        second = catalog.prices.settings

    # then
    assert module.settings is Settings
    assert (first.label, second.label) == ("first", "second")
    assert first is not second


async def test_invalid_settings_fail_before_activation_and_allow_retry(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    monkeypatch.delenv("FASTSPROUT_TEST_MODULE_LABEL", raising=False)
    module = Module(Catalog, Settings)

    # when
    with pytest.raises(FastSproutError, match=r"Settings: label: missing"):
        async with module:
            pytest.fail("Settings validation must happen before activation")
    monkeypatch.setenv("FASTSPROUT_TEST_MODULE_LABEL", "recovered")
    async with module as catalog:
        await catalog.prices.read()
        settings = catalog.prices.settings

    # then
    assert settings.label == "recovered"


async def test_invalid_settings_message_does_not_expose_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    class PortSettings(BaseSettings):
        port: int

    monkeypatch.setenv("PORT", "secret-not-a-number")

    # when
    with pytest.raises(FastSproutError, match="port: int_parsing") as failure:
        async with Module(Catalog, PortSettings):
            pytest.fail("Invalid settings were accepted")

    # then
    assert "secret-not-a-number" not in str(failure.value)
    assert "secret-not-a-number" not in "".join(format_exception(failure.value))


async def test_invalid_mapping_key_is_not_exposed_in_settings_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    class MappingSettings(BaseSettings):
        limits: dict[str, int]

    monkeypatch.setenv("LIMITS", '{"secret-key": "secret-value"}')

    # when
    with pytest.raises(
        FastSproutError, match=r"limits.*int_parsing"
    ) as failure:
        async with Module(Catalog, MappingSettings):
            pytest.fail("Invalid settings were accepted")

    # then
    assert "secret-key" not in "".join(format_exception(failure.value))
    assert "secret-value" not in "".join(format_exception(failure.value))


async def test_invalid_settings_source_is_reported_without_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    class MappingSettings(BaseSettings):
        limits: dict[str, int]

    monkeypatch.setenv("LIMITS", "secret-not-json")

    # when
    with pytest.raises(FastSproutError, match="MappingSettings") as failure:
        async with Module(Catalog, MappingSettings):
            pytest.fail("Invalid settings were accepted")

    # then
    assert isinstance(failure.value, SettingsError)
    assert isinstance(failure.value, ValueError)
    assert "secret-not-json" not in "".join(format_exception(failure.value))


async def test_custom_settings_source_error_does_not_expose_details() -> None:
    # given
    class CustomSettings(BaseSettings):
        def __init__(self) -> None:
            raise SettingsError("secret-source-error")

    # when
    with pytest.raises(FastSproutError, match="CustomSettings") as failure:
        async with Module(Catalog, CustomSettings):
            pytest.fail("Invalid settings were accepted")

    # then
    assert isinstance(failure.value, SettingsError)
    assert "secret-source-error" not in "".join(format_exception(failure.value))


@pytest.mark.parametrize(
    ("alias", "expected"),
    [
        ("PORT_ALIAS", "PORT_ALIAS"),
        (AliasPath("CONFIG", "port"), "CONFIG"),
        (AliasChoices("PORT_ALIAS", "SECONDARY"), "PORT_ALIAS"),
        (AliasChoices(AliasPath("CONFIG", "port"), "SECONDARY"), "CONFIG"),
    ],
)
async def test_settings_error_identifies_declared_validation_alias(
    monkeypatch: pytest.MonkeyPatch,
    alias: str | AliasPath | AliasChoices,
    expected: str,
) -> None:
    # given
    class AliasSettings(BaseSettings):
        port: int = Field(validation_alias=alias)

    monkeypatch.setenv("PORT_ALIAS", "invalid")
    monkeypatch.setenv("CONFIG", '{"port": "invalid"}')
    # when
    with pytest.raises(FastSproutError) as failure:
        async with Module(Catalog, AliasSettings):
            pytest.fail("Invalid settings were accepted")

    # then
    assert f"{expected}: int_parsing" in str(failure.value)


async def test_settings_error_does_not_expose_extra_dotenv_keys(
    tmp_path: Path,
) -> None:
    # given
    dotenv = tmp_path / ".env"
    dotenv.write_text("SECRET_TOKEN=secret-value\n")

    class StrictSettings(BaseSettings):
        model_config = SettingsConfigDict(env_file=dotenv, extra="forbid")

    # when
    with pytest.raises(FastSproutError, match="extra_forbidden") as failure:
        async with Module(Catalog, StrictSettings):
            pytest.fail("Extra settings were accepted")

    # then
    output = "".join(format_exception(failure.value)).lower()
    assert "secret_token" not in output
    assert "secret-value" not in output


async def test_settings_model_validation_error_identifies_model() -> None:
    # given
    class InvalidSettings(BaseSettings):
        @model_validator(mode="after")
        def validate_model(self) -> "InvalidSettings":
            raise ValueError("invalid combination")

    # when
    with pytest.raises(FastSproutError, match="<model>: value_error"):
        async with Module(Catalog, InvalidSettings):
            pytest.fail("Invalid settings were accepted")


async def test_explicit_settings_instance_takes_precedence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # given
    monkeypatch.setenv("FASTSPROUT_TEST_MODULE_LABEL", "environment")
    expected = Settings(label="explicit")

    # when
    async with Module(Catalog, expected) as catalog:
        await catalog.prices.read()
        actual = catalog.prices.settings

    # then
    assert actual is expected


async def test_module_settings_can_opt_in_to_dotenv(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # given
    dotenv = tmp_path / ".env"
    dotenv.write_text("FASTSPROUT_TEST_MODULE_LABEL=from-file\n")
    monkeypatch.delenv("FASTSPROUT_TEST_MODULE_LABEL", raising=False)

    class DotenvSettings(Settings):
        model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
            env_prefix="FASTSPROUT_TEST_MODULE_", env_file=dotenv
        )

    # when
    async with Module(Catalog, DotenvSettings) as catalog:
        await catalog.prices.read()
        from_file = catalog.prices.settings
    monkeypatch.setenv("FASTSPROUT_TEST_MODULE_LABEL", "from-environment")
    async with Module(Catalog, DotenvSettings) as catalog:
        await catalog.prices.read()
        from_environment = catalog.prices.settings
    explicit = DotenvSettings(label="explicit")
    async with Module(Catalog, explicit) as catalog:
        await catalog.prices.read()
        from_instance = catalog.prices.settings

    # then
    assert from_file.label == "from-file"
    assert from_environment.label == "from-environment"
    assert from_instance is explicit
