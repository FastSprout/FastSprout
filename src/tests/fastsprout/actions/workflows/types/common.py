from fastsprout.core import BaseSchema


class AmountSchema(BaseSchema):
    value: int


class ComputedSchema(BaseSchema):
    value: int
    request_id: str
