"""Generate synthetic entity samples for reusable service tests."""

from collections.abc import Iterator
from inspect import Parameter, signature
from operator import eq, ge, le
from types import EllipsisType
from typing import get_args, get_origin

from fastsprout.core import UUID, Decimal, FastSproutError
from fastsprout.core.dto.conversion import field_names, writable_names
from fastsprout.core.fields.conditions import Eq, Gte, Lte
from fastsprout.core.fields.field_predicate import FieldPredicate
from fastsprout.core.types.identificable import IdentificatableType
from fastsprout.data.entity import Entitieable
from fastsprout.testing.core.properties import (
    HypothesisException,
    Phase,
    find,
    settings,
    strategies,
)

__all__ = [
    "GENERATION_SETTINGS",
    "bound_cases",
    "check_bulk_samples",
    "check_distinct",
    "equality_cases",
    "field_name",
    "generate",
    "generate_many",
    "generic_model",
]

GENERATION_SETTINGS = settings(database=None, derandomize=True, deadline=None)
SAMPLE_SETTINGS = settings(parent=GENERATION_SETTINGS, phases=(Phase.generate,))


def field_name(entity: type[object], name: str) -> str:
    fields: object = getattr(entity, "__pydantic_fields__", {})
    if isinstance(fields, dict):
        return next(
            (
                field
                for field, info in fields.items()
                if isinstance(field, str)
                and getattr(info, "alias", None) == name
            ),
            name,
        )
    return name


def numeric_limits[I: IdentificatableType, R](
    entity: type[Entitieable[I, R]],
) -> dict[str, set[int | float | Decimal]]:
    limits: dict[str, set[int | float | Decimal]] = {}
    for name, parameter in signature(entity).parameters.items():
        for constraint in get_args(parameter.annotation)[1:]:
            bound: object = getattr(
                constraint, "ge", getattr(constraint, "le", None)
            )
            if isinstance(bound, (int, float, Decimal)):
                limits.setdefault(field_name(entity, name), set()).add(bound)
    return limits


def numeric_values[E: Entitieable](
    entities: list[E], name: str
) -> set[int | float | Decimal]:
    return {
        value
        for item in entities
        if isinstance(value := getattr(item, name, None), (int, float, Decimal))
    }


def bound_cases[E: Entitieable](
    entities: list[E], read_schema: type[E] | None = None
) -> Iterator[tuple[FieldPredicate[E], list[E]]]:
    """Build comparisons from generated values and inclusive numeric limits."""
    if not entities:
        return
    entity = type(entities[0])
    readable = field_names(read_schema or entity, "read")
    limits = numeric_limits(entity)
    for name in sorted(readable):
        bounds = limits.get(name, set()) | numeric_values(entities, name)
        for bound in sorted(bounds):
            for condition, compare in ((Eq, eq), (Gte, ge), (Lte, le)):
                matching = [
                    item
                    for item in entities
                    if isinstance(
                        value := getattr(item, name, None),
                        (int, float, Decimal),
                    )
                    and compare(value, bound)
                ]
                yield FieldPredicate(entity, name, condition(bound)), matching


def equality_cases[E: Entitieable](
    entities: list[E], read_schema: type[E] | None = None
) -> Iterator[tuple[FieldPredicate[E], list[E]]]:
    if not entities:
        return
    entity = type(entities[0])
    fields = field_names(entity, "read") & field_names(
        read_schema or entity, "read"
    )
    for name in sorted(fields - {"id"}):
        values = {
            value
            for item in entities
            if isinstance(value := getattr(item, name), (str, UUID))
        }
        for value in sorted(values, key=str):
            matching = [
                item for item in entities if getattr(item, name) == value
            ]
            yield FieldPredicate(entity, name, Eq(value)), matching


def check_distinct[E: Entitieable](entities: list[E]) -> None:
    assert len({item.id for item in entities}) == len(entities) >= 2


def check_bulk_samples[E: Entitieable](
    entities: list[E], updates: list[E]
) -> None:
    check_distinct(entities)
    assert [item.id for item in entities] == [item.id for item in updates]
    assert all(
        before != after for before, after in zip(entities, updates, strict=True)
    )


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


def bounded_decimal(
    annotation: object,
) -> strategies.SearchStrategy[Decimal] | None:
    parts = get_args(annotation)
    if not parts or (
        parts[0] is not Decimal
        and tuple(part for part in get_args(parts[0]) if part is not type(None))
        != (Decimal,)
    ):
        return None
    if any(
        getattr(part, name, None) is not None
        for part in parts[1:]
        for name in ("multiple_of", "max_digits", "decimal_places")
    ):
        return None
    exclusive_lower = [
        Decimal(str(value))
        for part in parts[1:]
        if isinstance(value := getattr(part, "gt", None), (int, float, Decimal))
    ]
    exclusive_upper = [
        Decimal(str(value))
        for part in parts[1:]
        if isinstance(value := getattr(part, "lt", None), (int, float, Decimal))
    ]
    lower = [
        Decimal(str(value))
        for part in parts[1:]
        if isinstance(value := getattr(part, "ge", None), (int, float, Decimal))
    ]
    upper = [
        Decimal(str(value))
        for part in parts[1:]
        if isinstance(value := getattr(part, "le", None), (int, float, Decimal))
    ]
    lower.extend(exclusive_lower)
    upper.extend(exclusive_upper)
    if not lower and not upper:
        return None
    values = strategies.decimals(
        min_value=max(lower) if lower else None,
        max_value=min(upper) if upper else None,
        allow_nan=False,
        allow_infinity=False,
    )
    if exclusive_lower or exclusive_upper:
        return values.filter(
            lambda value: (
                all(value > bound for bound in exclusive_lower)
                and all(value < bound for bound in exclusive_upper)
            )
        )
    return values


def inferred_defaults[I: IdentificatableType, R](
    entity: type[Entitieable[I, R]],
) -> dict[str, EllipsisType | strategies.SearchStrategy[Decimal]]:
    inferred: dict[str, EllipsisType | strategies.SearchStrategy[Decimal]] = {}
    for param in signature(entity).parameters.values():
        if param.name == "id" or param.kind not in (
            Parameter.POSITIONAL_OR_KEYWORD,
            Parameter.KEYWORD_ONLY,
        ):
            continue
        decimal = bounded_decimal(param.annotation)
        if decimal is not None:
            inferred[param.name] = decimal
        elif param.default is not Parameter.empty:
            inferred[param.name] = ...
    return inferred


def sample_settings(
    inferred: dict[str, EllipsisType | strategies.SearchStrategy[Decimal]],
) -> settings:
    # Shrink decimal samples to avoid excess precision on database round trips.
    if any(value is not ... for value in inferred.values()):
        return GENERATION_SETTINGS
    return SAMPLE_SETTINGS


def generate[E: Entitieable](entity: type[E], original: E | None = None) -> E:
    """Generate an entity or a changed version with the same identifier."""
    try:
        inferred = inferred_defaults(entity)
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
                entity,
                id=strategies.just(original.id),
                **(inferred | protected),
            )
        else:
            values = strategies.builds(entity, **inferred)
        return find(
            values,
            lambda value: original is None or value != original,
            settings=sample_settings(inferred),
        )
    except (
        HypothesisException,
        TypeError,
        ValueError,
        ArithmeticError,
    ) as error:
        raise FastSproutError(
            f"Cannot generate {'updated ' if original is not None else ''}"
            f"{entity.__qualname__}; provide a sample or override the fixture"
        ) from error


def generate_many[E: Entitieable](entity: type[E]) -> list[E]:
    """Generate two entities with distinct identifiers."""
    try:
        inferred = inferred_defaults(entity)
        values = strategies.lists(
            strategies.builds(entity, **inferred),
            min_size=2,
            max_size=2,
            unique_by=lambda value: value.id,
        )
        return find(values, lambda _: True, settings=sample_settings(inferred))
    except (
        HypothesisException,
        TypeError,
        ValueError,
        ArithmeticError,
    ) as error:
        raise FastSproutError(
            f"Cannot generate distinct {entity.__qualname__} samples; "
            "override the bulk_entities fixture"
        ) from error
