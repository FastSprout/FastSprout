"""Generate configuration references from the selected module definitions."""

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from copy import copy
from typing import get_args

from pydantic import BaseModel
from pydantic.fields import FieldInfo
from pydantic_settings_export import (
    DotEnvGenerator,
    MarkdownGenerator,
    PSESettings,
    SettingsInfoModel,
)

from fastsprout.core import FastSproutError

from ..protocols.settings_exportable import ExportSettingsable
from .inspection import module_selection
from .runtime import Boot

__all__ = ["configuration"]


def settings_fields(
    model: type[BaseModel],
) -> Iterator[tuple[type[BaseModel], str, FieldInfo]]:
    pending: list[object] = [model]
    seen: set[type[BaseModel]] = set()
    while pending:
        annotation = pending.pop()
        pending.extend(get_args(annotation))
        if (
            not isinstance(annotation, type)
            or not issubclass(annotation, BaseModel)
            or annotation in seen
        ):
            continue
        seen.add(annotation)
        for name, field in annotation.model_fields.items():
            pending.append(field.annotation)
            yield annotation, name, field


@contextmanager
def safe_defaults(model: type[BaseModel]) -> Iterator[None]:
    """Avoid executing arbitrary default factories while inspecting definitions."""
    replaced: list[tuple[type[BaseModel], str, FieldInfo]] = []
    try:
        for parent, name, field in settings_fields(model):
            if field.default_factory is not None:
                replacement = copy(field)
                replacement.default_factory = None
                replacement.default = "<computed at runtime>"
                parent.model_fields[name] = replacement
                replaced.append((parent, name, field))
        yield
    finally:
        for parent, name, original in replaced:
            parent.model_fields[name] = original


def check_collisions(
    info: ExportSettingsable, owner: str, owners: list[tuple[str, bool, str]]
) -> None:
    pending = [info]
    while pending:
        item = pending.pop()
        case_sensitive = item.case_sensitive and sys.platform != "win32"
        for field in item.fields:
            names = []
            for name in set(field.env_names):
                identity = f"{owner}.{field.name}"
                previous = next(
                    (
                        previous
                        for existing, sensitive, previous in owners
                        if name == existing
                        or (
                            not (case_sensitive and sensitive)
                            and name.casefold() == existing.casefold()
                        )
                    ),
                    None,
                )
                if previous is not None:
                    display = name if item.case_sensitive else name.upper()
                    raise FastSproutError(
                        f"Environment variable {display} is declared by both {previous} and {identity}"
                    )
                names.append((name, case_sensitive, identity))
            owners.extend(names)
        pending.extend(
            child for child in item.child_settings if child.env_accessible
        )


def configuration(boot: Boot) -> tuple[str, str]:
    """Describe module settings without constructing them or starting modules."""
    graph, namespaces = module_selection(boot)
    modules = []
    for module in graph.order():
        distribution = graph.distribution(module.facade)
        owner = (
            distribution.metadata["Name"]
            if distribution is not None
            else f"{module.facade.__module__}.{module.facade.__qualname__}"
        )
        modules.append((owner, module.settings))
    modules.extend(
        (name, module.settings) for name, module in namespaces.items()
    )
    exporter_settings = PSESettings.model_construct(respect_exclude=True)
    dotenv, markdown = (
        DotEnvGenerator(exporter_settings),
        MarkdownGenerator(exporter_settings),
    )
    environment: list[str] = []
    reference: list[str] = ["# Configuration\n"]
    owners: list[tuple[str, bool, str]] = []
    for owner, settings in modules:
        if settings is None:
            continue
        model = settings if isinstance(settings, type) else type(settings)
        with safe_defaults(model):
            info = SettingsInfoModel.from_settings_model(
                model, exporter_settings
            )
        check_collisions(info, owner, owners)
        environment.append(f"# {owner}\n\n{dotenv.generate(info)}")
        reference.append(
            f"## {owner}\n\n{markdown.generate_single(info, level=3)}"
        )
    return "\n".join(environment), "\n".join(reference)
