"""Declare typed fields on a dataclass without runtime validation.

Use Field[T] as you would with BaseSchema. An instance holds the field value;
Point.x gives you a reference to the field.
"""

from fastsprout.core.decorators import typed_dataclass
from fastsprout.core.fields import Field


@typed_dataclass
class Point:
    x: Field[int]
    y: Field[int]
    label: Field[str]


def main() -> None:
    p = Point(x=1, y=2, label="origin-ish")

    print(p)
    print(Point.x)


if __name__ == "__main__":
    main()
