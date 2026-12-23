"""Generate configuration from selected modules without activating them."""

import json
import runpy
import sys
from pathlib import Path
from typing import ClassVar

import pytest
from pydantic_settings import BaseSettings, SettingsConfigDict

from fastsprout.boot import Boot
from fastsprout.boot.implementation.settings_export import configuration
from fastsprout.core import BaseSchema, FastSproutError, PydanticField
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Facade, Module

from .conftest import load_installed_module


class CatalogSettings(BaseSettings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="CATALOG_"
    )
    label: str = "default"


class OtherSettings(BaseSettings):
    label: str = PydanticField(
        validation_alias="CATALOG_LABEL", default="other"
    )


def fail_if_called() -> str:
    pytest.fail("Settings inspection must not execute a default factory")


class FactorySettings(BaseSettings):
    item: str = PydanticField(default_factory=fail_if_called)


class NestedSchema(BaseSchema):
    value: str = PydanticField(default_factory=fail_if_called)


class NestedSettings(BaseSettings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_prefix="NESTED_", env_nested_delimiter="__"
    )
    child: NestedSchema = PydanticField(default_factory=NestedSchema)


class TestSettingsExport:
    def test_settings_instance_values_are_not_exported(self) -> None:
        # given
        api = Rest()
        api.include(
            Module.from_namespace("catalog", CatalogSettings(label="secret"))
        )

        # when
        dotenv, reference = configuration(Boot(api))

        # then
        assert "default" in dotenv and "default" in reference
        assert "secret" not in dotenv and "secret" not in reference

    def test_definitions_include_installed_and_inline_facades(
        self, installed_modules: Path
    ) -> None:
        # given
        first = load_installed_module("example_a")
        second = load_installed_module("example_b")
        api = Rest()
        api.include(second.module, Module(Facade, FactorySettings))
        original = FactorySettings.model_fields["item"]

        # when
        dotenv, reference = configuration(Boot(api))

        # then
        assert "example-b" in dotenv and "B_SUFFIX" not in dotenv
        assert (
            "computed at runtime" in dotenv
            and "computed at runtime" in reference
        )
        assert FactorySettings.model_fields["item"] is original
        assert first.events == second.events == []

    def test_alias_collision_reports_both_owners(self) -> None:
        # given
        api = Rest()
        api.include(
            Module.from_namespace("catalog", CatalogSettings),
            Module.from_namespace("other", OtherSettings),
        )

        # when
        with pytest.raises(FastSproutError, match="CATALOG_LABEL") as error:
            configuration(Boot(api))

        # then
        assert "catalog.label" in str(error.value)
        assert "other.label" in str(error.value)

    def test_nested_defaults_do_not_execute_and_are_restored(self) -> None:
        # given
        api = Rest()
        api.include(Module.from_namespace("nested", NestedSettings))
        original = NestedSchema.model_fields["value"]

        # when
        dotenv, reference = configuration(Boot(api))

        # then
        assert (
            "NESTED_CHILD__VALUE" in dotenv
            and "NESTED_CHILD__VALUE" in reference
        )
        assert "computed at runtime" in dotenv
        assert NestedSchema.model_fields["value"] is original

    @pytest.mark.parametrize(
        ("sensitive", "platform", "conflict"),
        [
            (True, "darwin", False),
            (False, "darwin", True),
            (True, "win32", True),
        ],
    )
    def test_case_sensitive_names_only_conflict_when_they_overlap(
        self,
        sensitive: bool,
        platform: str,
        conflict: bool,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # given
        monkeypatch.setattr(sys, "platform", platform)

        class UpperSettings(BaseSettings):
            model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
                case_sensitive=sensitive
            )
            value: str = PydanticField("a", validation_alias="KEY")

        class LowerSettings(BaseSettings):
            model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
                case_sensitive=True
            )
            value: str = PydanticField("b", validation_alias="key")

        api = Rest()
        api.include(
            Module.from_namespace("upper", UpperSettings),
            Module.from_namespace("lower", LowerSettings),
        )

        # when
        if conflict:
            with pytest.raises(FastSproutError, match="key"):
                configuration(Boot(api))
            return
        dotenv, _ = configuration(Boot(api))

        # then
        assert "KEY=" in dotenv and "key=" in dotenv

    def test_worker_loads_a_direct_application(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        (tmp_path / "settings_export_app.py").write_text(
            "from fastsprout.boot import Boot\napp = Boot()\n"
        )
        monkeypatch.syspath_prepend(str(tmp_path))
        monkeypatch.setattr(sys, "path", sys.path.copy())
        destination = tmp_path / "output.json"
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "worker",
                "settings_export_app:app",
                "",
                str(destination),
                json.dumps([str(tmp_path), str(tmp_path)]),
                "settings",
                "true",
                "false",
            ],
        )

        # when
        runpy.run_module(
            "fastsprout.boot.implementation.export_worker",
            run_name="__main__",
        )

        # then
        assert json.loads(destination.read_text()) == ["", "# Configuration\n"]
        assert sys.path.count(str(tmp_path.resolve())) == 1

    @pytest.mark.parametrize("paths", ["null", "[1]"])
    def test_worker_rejects_invalid_search_paths(
        self, paths: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        destination = tmp_path / "output.json"
        monkeypatch.setattr(
            sys,
            "argv",
            [
                "worker",
                "unused:app",
                "",
                str(destination),
                paths,
                "settings",
                "true",
                "false",
            ],
        )

        # when
        with pytest.raises(
            FastSproutError, match="Invalid project export search path"
        ):
            runpy.run_module(
                "fastsprout.boot.implementation.export_worker",
                run_name="__main__",
            )

        # then
        assert not destination.exists()
