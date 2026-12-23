"""Field defaults and required fields for a DTO constructor."""

from collections.abc import Callable, Mapping
from copy import deepcopy
from dataclasses import MISSING, fields, is_dataclass
from typing import TYPE_CHECKING, NamedTuple

from ..fields.field import Field
from ..types.undefined import Undefined

if TYPE_CHECKING:
    from pydantic.fields import FieldInfo

__all__ = ["DTODefinition", "collect_definition"]


class DTODefinition(NamedTuple):
    allowed: frozenset[str]
    required: frozenset[str]
    defaults: dict[str, Callable[[dict[str, object]], object]]


def copy_default(value: object) -> Callable[[dict[str, object]], object]:
    return lambda _: deepcopy(value)


def factory_default(
    factory: Callable[[], object],
) -> Callable[[dict[str, object]], object]:
    return lambda _: factory()


def model_default(field: "FieldInfo") -> Callable[[dict[str, object]], object]:
    return lambda data: field.get_default(
        call_default_factory=True, validated_data=data
    )


def collect_definition[Value, Owner, Orm](
    source: type,
    allowed: frozenset[str],
    descriptors: dict[str, Field[Value, Owner, Orm]],
) -> DTODefinition:
    model_fields: Mapping[str, FieldInfo] | None = getattr(
        source, "model_fields", None
    )
    if model_fields is not None:
        defaults = {
            name: model_default(field)
            for name, field in model_fields.items()
            if name in allowed and not field.is_required()
        }
    elif is_dataclass(source):
        defaults = {
            field.name: factory_default(field.default_factory)
            if field.default_factory is not MISSING
            else copy_default(field.default)
            for field in fields(source)
            if field.name in allowed
            and (
                field.default is not MISSING
                or field.default_factory is not MISSING
            )
        }
    else:
        defaults = {}
    descriptor_defaults(descriptors, allowed, defaults)
    return DTODefinition(allowed, allowed - defaults.keys(), defaults)


def descriptor_defaults[Value, Owner, Orm](
    descriptors: dict[str, Field[Value, Owner, Orm]],
    allowed: frozenset[str],
    defaults: dict[str, Callable[[dict[str, object]], object]],
) -> None:
    for name in allowed - defaults.keys():
        field = descriptors[name]
        if field.default_factory is not None:
            defaults[name] = factory_default(field.default_factory)
        elif field.default is not Undefined:
            defaults[name] = copy_default(field.default)
