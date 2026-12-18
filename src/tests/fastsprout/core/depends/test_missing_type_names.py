"""Distinguish unavailable types from names used in annotation metadata."""

from typing import Annotated, ForwardRef, Literal

import pytest

from fastsprout.core.depends.signature import missing_type_name


@pytest.mark.parametrize(
    ("annotation", "expected"),
    [
        ("Missing", True),
        ("list['Missing']", True),
        ("Missing.Schema", True),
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
