"""Request schemas used by the REST testing contract."""

from fastsprout.core import BaseSchema


class BookCreateSchema(BaseSchema):
    title: str
