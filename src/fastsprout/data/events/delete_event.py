from fastsprout.core.event import Event
from fastsprout.core.types.protocols.identificable import Identificatable

__all__ = ["DeleteEvent"]


class DeleteEvent[ID: Identificatable](Event):
    id: ID
