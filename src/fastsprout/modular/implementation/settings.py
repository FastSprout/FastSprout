"""Load module-owned settings without exposing input in errors."""

from pydantic import AliasChoices, ValidationError
from pydantic_settings import BaseSettings, SettingsError

from fastsprout.core import FastSproutError

__all__ = ["load_settings"]


class ModuleSettingsError(FastSproutError, SettingsError):
    """A settings source could not provide configuration."""


def validation_fields(
    settings: type[BaseSettings], error: ValidationError
) -> str:
    names = set(settings.model_fields)
    for name, field in settings.model_fields.items():
        names.add(field.alias or name)
        alias = field.validation_alias
        if alias is not None:
            choices = (
                alias
                if isinstance(alias, AliasChoices)
                else AliasChoices(alias)
            )
            names.update(str(path[0]) for path in choices.convert_to_aliases())
    return ", ".join(
        f"{issue['loc'][0] if issue['loc'] and issue['loc'][0] in names else '<model>'}: {issue['type']}"
        for issue in error.errors(include_input=False, include_url=False)
    )


def load_settings[S: BaseSettings](settings: S | type[S] | None) -> S | None:
    if not isinstance(settings, type):
        return settings
    try:
        return settings()
    except SettingsError:
        raise ModuleSettingsError(
            f"Cannot load settings for {settings.__qualname__}; "
            "check environment and configured settings sources"
        ) from None
    except ValidationError as error:
        raise FastSproutError(
            f"Invalid settings for {settings.__qualname__}: "
            f"{validation_fields(settings, error)}"
        ) from None
