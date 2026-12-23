"""Read and write camelCase aliases on a BaseSchema model.

Declare fields with `Field[T]`. At runtime `instance.field` returns `T`,
while `Class.field` returns a `FieldRef` (class-bound reference).
"""

from fastsprout.core.fields import Field
from fastsprout.core.schema import BaseSchema


class HeroSchema(BaseSchema):
    id: Field[int]
    name: Field[str]
    is_active: Field[bool]


def main() -> None:
    hero = HeroSchema(id=1, name="SuperMan", is_active=True)

    # Class access returns FieldRef, not the raw descriptor.
    ref = HeroSchema.name

    # camelCase aliasing on input/output.
    payload = {"id": 2, "name": "Spider", "isActive": False}
    parsed = HeroSchema.model_validate(payload)

    print(hero)
    print(ref)
    print(parsed.model_dump(by_alias=True))


if __name__ == "__main__":
    main()
