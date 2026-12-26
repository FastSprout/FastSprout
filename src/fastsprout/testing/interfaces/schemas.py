"""Response fields needed by reusable REST tests."""

from fastsprout.core import BaseSchema

__all__ = [
    "IdentifierSchema",
    "IdentifiersPageSchema",
    "ValidationIssueSchema",
    "ValidationProblemSchema",
]


class IdentifierSchema(BaseSchema):
    id: str | int


class IdentifiersPageSchema(BaseSchema):
    items: list[IdentifierSchema]
    total: int


class ValidationIssueSchema(BaseSchema):
    loc: list[str | int]


class ValidationProblemSchema(BaseSchema):
    detail: list[ValidationIssueSchema]
