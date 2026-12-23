"""Read a typed SQLAlchemy column through FieldRef.orm."""

from typing import assert_type

from fastsprout.core import Field, ReadField
from fastsprout.data.backend.sql import Mapped, SQLEntity, SQLField


class HeroEntity(SQLEntity[int]):
    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str]


def main() -> None:
    hero = HeroEntity(id=1, name="SuperMan")
    print(hero.name)

    column = assert_type(HeroEntity.name.orm, Mapped[str])
    print(column)
    print(HeroEntity.name.set("Spider"))


if __name__ == "__main__":
    main()
