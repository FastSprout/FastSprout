from fastsprout.core.event import Event
from fastsprout.data.entity import Entitieable

__all__ = ["CreateEvent"]


class CreateEvent[E: Entitieable](Event):
    entity: E
