"""One-declaration SQL relationships for entity graphs."""

from typing import cast, get_args

from pydantic_core import PydanticUndefined
from sqlmodel import Field as SQLPydField
from sqlmodel import Relationship as SQLRelationship
from sqlmodel.main import RelationshipInfo

from fastsprout.core import Field
from fastsprout.core.exceptions import FastSproutTypeError
from fastsprout.core.fields.field import FieldConstraints
from fastsprout.core.types.undefined import Undefined

__all__ = ["Relationship", "inject_relationship_keys"]


def Relationship[T]() -> Field[T]:  # noqa: N802
    """Declare an entity relation; SQL entities derive its foreign key."""
    relation = SQLRelationship()
    relation.__fastsprout_auto__ = True
    return cast(Field[T], relation)


def inject_relationship_keys(
    name: str,
    annotations: dict[str, object],
    namespace: dict[str, object],
) -> list[str]:
    keys: list[str] = []
    for fname, annotation in tuple(annotations.items()):
        relation = namespace.get(fname)
        if not isinstance(relation, RelationshipInfo) or not getattr(
            relation, "__fastsprout_auto__", False
        ):
            continue
        optional = type(None) in get_args(annotation)
        target = next(
            (arg for arg in get_args(annotation) if arg is not type(None)),
            annotation,
        )
        table = getattr(target, "__table__", None)
        model_fields = getattr(target, "model_fields", {})
        if table is None or "id" not in model_fields:
            raise FastSproutTypeError(
                f"Relationship {name}.{fname} requires a mapped entity"
            )
        fk_name = f"{fname}_id"
        key_type = model_fields["id"].annotation | None
        key = namespace.get(fk_name)
        if annotations.get(fk_name, key_type) != key_type or (
            key is not None and not isinstance(key, Field)
        ):
            raise FastSproutTypeError(
                f"Relationship {name}.{fname} already has {fk_name}; "
                f"declare it as a field of type {key_type}"
            )
        annotations[fk_name] = key_type
        keys.append(fk_name)
        default = key.default if isinstance(key, Field) else None
        factory = key.default_factory if isinstance(key, Field) else None
        constraints: FieldConstraints = (
            key.constraints if isinstance(key, Field) else {}
        )
        default = None if default is Undefined else default
        namespace[fk_name] = SQLPydField(
            default=PydanticUndefined if factory is not None else default,
            default_factory=factory,
            foreign_key=f"{table.name}.id",
            nullable=optional,
            **constraints,
        )
    return keys
