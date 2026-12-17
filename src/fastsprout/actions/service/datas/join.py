"""Declare and load related entities for DataS reads."""

from typing import Any

from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.fields.conditions import In
from fastsprout.core.fields.field_predicate import FieldPredicate
from fastsprout.core.fields.field_ref import FieldRef
from fastsprout.core.types.identificable import IdentificatorType
from fastsprout.data import DataR
from fastsprout.data.entity import Entitieable

__all__ = ["Join", "declared_joins"]


class Join[E: Entitieable, Key: IdentificatorType]:
    """Load entities referenced by a DataS field."""

    def __init__(
        self,
        field: FieldRef[E, Key, Any] | FieldRef[E, Key | None, Any],
        target: type[Entitieable[Key, Any]],
        *,
        name: str,
    ) -> None:
        self.name = name
        self.field = field
        self.target = target

    async def load(
        self, rows: list[E], datar: DataR
    ) -> dict[Key, Entitieable[Key, Any]]:
        keys = {key for row in rows if (key := self.field(row)) is not None}
        if not keys:
            return {}
        ability = datar.ability(self.target)
        query = ability.query_for().where(
            FieldPredicate(self.target, "id", In(keys))
        )
        return {entity.id: entity for entity in await ability.find_all(query)}


def declared_joins[E: Entitieable](
    joins: tuple[Join[E, Any], ...], entity: type[E], readable: frozenset[str]
) -> tuple[Join[E, Any], ...]:
    names: set[str] = set()
    for join in joins:
        name = join.name
        field = join.field
        if not name.isidentifier() or name.startswith("_") or name in names:
            raise FastSproutError(
                f"Invalid or duplicate DataS join name {name!r}"
            )
        if field.entity_cls is not entity or field.name not in readable:
            raise FastSproutError(
                f"DataS join {name!r} requires a readable field on {entity.__name__}"
            )
        names.add(name)
    return joins
