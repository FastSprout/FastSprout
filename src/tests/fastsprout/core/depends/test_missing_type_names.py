"""Distinguish unavailable types from names used in annotation metadata."""

from typing import Annotated, ForwardRef, Literal

import pytest

from fastsprout.actions import action
from fastsprout.core import BaseSchema
from fastsprout.core.depends.signature import missing_type_name
from fastsprout.interfaces.rest import rest


class InputSchema(BaseSchema):
    value: int


class BrokenGeneric:
    def __class_getitem__(cls, item: object) -> object:
        raise NameError("generic failed", name="Missing")


@pytest.mark.parametrize(
    ("annotation", "expected"),
    [
        ("Missing", True),
        ("list['Missing']", True),
        ("Missing | None", True),
        ("Missing.Schema", True),
        ("Callable[[Missing], int]", True),
        ("tuple[*Missing]", True),
        ("Annotated[list[Missing], metadata()]", True),
        ("Annotated[int, metadata(Missing)]", False),
        ("Literal['Missing']", False),
        (ForwardRef("Missing"), True),
        (ForwardRef("Missing", module="another_module"), False),
        (list[ForwardRef("Missing")], True),
        (Literal["Missing"], False),
        (Annotated[int, "Missing"], False),
    ],
)
def test_missing_names_belong_to_type_expressions(
    annotation: object, expected: bool
) -> None:
    namespace = {"Annotated": Annotated, "Literal": Literal}
    assert missing_type_name(annotation, namespace, "Missing") is expected


def test_error_from_a_generic_constructor_is_not_a_missing_type() -> None:
    async def native_calculate(
        self: object, request: InputSchema
    ) -> InputSchema:
        return request

    native_calculate.__annotations__["return"] = 'BrokenGeneric["Missing"]'
    with pytest.raises(NameError, match="generic failed"):

        @rest
        class CatalogService:
            calculate = action(native_calculate)
