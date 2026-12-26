from fastsprout.core.event import Event
from fastsprout.data.entity import Entitieable

__all__ = ["UpdateEvent"]


class UpdateEvent[E: Entitieable](Event):
    entity: E
