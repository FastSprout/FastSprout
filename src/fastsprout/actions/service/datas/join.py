"""Declare and load related entities for DataS reads."""

from collections.abc import Sequence
from typing import Final, cast

from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.fields.conditions import In
from fastsprout.core.fields.field_predicate import FieldPredicate
from fastsprout.core.types.identificable import IdentificatorType
from fastsprout.data import DataR
from fastsprout.data.entity import Entitieable

from .protocols.joinable import Joinable, JoinFieldReadable

__all__ = ["Join", "declared_joins"]


class Join[E: Entitieable, Key: IdentificatorType]:
    """Load entities referenced by a DataS field."""

    def __init__[Resource](
        self,
        field: JoinFieldReadable[E, Key],
        target: type[Entitieable[Key, Resource]],
        *,
        name: str,
    ) -> None:
        self.name = name
        self.field: Final[JoinFieldReadable[E, Key]] = field
        self.target: Final[type[Entitieable[IdentificatorType, object]]] = cast(
            type[Entitieable[IdentificatorType, object]], target
        )

    async def load(
        self, rows: Sequence[E], datar: DataR
    ) -> dict[IdentificatorType, Entitieable[IdentificatorType, object]]:
        keys = {key for row in rows if (key := self.field(row)) is not None}
        if not keys:
            return {}
        ability = datar.ability(self.target)
        query = ability.query_for().where(
            FieldPredicate(self.target, "id", In(keys))
        )
        return {entity.id: entity for entity in await ability.find_all(query)}


def declared_joins[E: Entitieable](
    joins: tuple[Joinable[E], ...],
    entity: type[E],
    readable: frozenset[str],
) -> tuple[Joinable[E], ...]:
    names: set[str] = set()
    for join in joins:
        name = join.name
        field = join.field
        if (
            not isinstance(name, str)
            or not name.isidentifier()
            or name.startswith("_")
            or name in names
        ):
            raise FastSproutError(
                f"Invalid or duplicate DataS join name {name!r}"
            )
        field_name = getattr(field, "name", None)
        if (
            not callable(field)
            or getattr(field, "entity_cls", None) is not entity
            or not isinstance(field_name, str)
            or field_name not in readable
        ):
            raise FastSproutError(
                f"DataS join {name!r} requires a readable field on {entity.__name__}"
            )
        names.add(name)
    return joins
