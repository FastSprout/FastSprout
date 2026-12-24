"""Generate synthetic entity samples for reusable service tests."""

from inspect import Parameter, signature
from typing import get_args, get_origin

from fastsprout.core import FastSproutError
from fastsprout.core.dto.conversion import writable_names
from fastsprout.data.entity import Entitieable
from fastsprout.testing.core.properties import (
    HypothesisException,
    find,
    settings,
    strategies,
)

__all__ = ["GENERATION_SETTINGS", "generate", "generate_many", "generic_model"]

GENERATION_SETTINGS = settings(database=None, derandomize=True, deadline=None)


def generic_model(
    owner: type[object], base: type[object]
) -> type[object] | None:
    """Find the concrete first type argument in an inherited generic."""
    for parent in owner.__mro__:
        for declared in vars(parent).get("__orig_bases__", ()):
            origin = get_origin(declared)
            arguments = get_args(declared)
            if (
                isinstance(origin, type)
                and issubclass(origin, base)
                and arguments
                and isinstance(model := arguments[0], type)
            ):
                return model
    return None


def generate[E: Entitieable](entity: type[E], original: E | None = None) -> E:
    """Generate an entity or a changed version with the same identifier."""
    try:
        inferred = {
            param.name: ...
            for param in signature(entity).parameters.values()
            if param.name != "id"
            and param.default is not Parameter.empty
            and param.kind
            in (Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY)
        }
        if original is not None:
            writable = writable_names(entity)
            protected = {
                param.name: strategies.just(getattr(original, param.name))
                for param in signature(entity).parameters.values()
                if param.name != "id"
                and param.name not in writable
                and param.kind
                in (Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY)
                and hasattr(original, param.name)
            }
            values = strategies.builds(
                entity, id=strategies.just(original.id), **(inferred | protected)
            )
        else:
            values = strategies.builds(entity, **inferred)
        return find(
            values,
            lambda value: original is None or value != original,
            settings=GENERATION_SETTINGS,
        )
    except (HypothesisException, TypeError, ValueError) as error:
        raise FastSproutError(
            f"Cannot generate {'updated ' if original is not None else ''}"
            f"{entity.__qualname__}; provide a sample or override the fixture"
        ) from error


def generate_many[E: Entitieable](entity: type[E]) -> list[E]:
    """Generate two entities with distinct identifiers."""
    try:
        values = strategies.lists(
            strategies.builds(entity),
            min_size=2,
            max_size=2,
            unique_by=lambda value: value.id,
        )
        return find(values, lambda _: True, settings=GENERATION_SETTINGS)
    except (HypothesisException, TypeError, ValueError) as error:
        raise FastSproutError(
            f"Cannot generate distinct {entity.__qualname__} samples; "
            "override the bulk_entities fixture"
        ) from error
