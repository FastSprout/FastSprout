from fastsprout.core import BaseSchema
from fastsprout.interfaces.events import Event


class MessageEvent(Event):
    value: int


class ReplySchema(BaseSchema):
    value: int
