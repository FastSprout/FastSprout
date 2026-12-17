"""Declare and load related entities for DataS reads."""

from collections.abc import Sequence
from typing import Final, Protocol, cast

from fastsprout.core.exceptions import FastSproutError
from fastsprout.core.fields.conditions import In
from fastsprout.core.fields.field_predicate import FieldPredicate
from fastsprout.core.fields.field_ref import FieldRef
from fastsprout.core.types.identificable import IdentificatorType
from fastsprout.data import DataR
from fastsprout.data.entity import Entitieable

__all__ = ["Join", "declared_joins"]


class JoinFieldReadable[E, Key](Protocol):
    @property
    def name(self) -> str: ...

    @property
    def entity_cls(self) -> type[E]: ...

    def __call__(self, entity: E, /) -> Key | None: ...


class Join[E: Entitieable, Key: IdentificatorType]:
    """Load entities referenced by a DataS field."""

    def __init__[Orm, Resource](
        self,
        field: FieldRef[E, Key, Orm] | FieldRef[E, Key | None, Orm],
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
    joins: tuple[Join[E, IdentificatorType], ...],
    entity: type[E],
    readable: frozenset[str],
) -> tuple[Join[E, IdentificatorType], ...]:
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
