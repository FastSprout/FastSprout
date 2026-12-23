from sqlalchemy.sql import Select

from fastsprout.data.backend.sql.data_backend import SQLDataBackend
from fastsprout.data.backend.sql.entity import SQLRecord
from fastsprout.data.backend.sql.streams.entity_stream import SQLEntityStream
from fastsprout.data.capabilities.protocols import Streamable
from fastsprout.data.capabilities.query import BaseQuery
from fastsprout.data.streams.protocols import AsyncEntityStreamable

__all__ = ["SQLStreamable"]


class SQLStreamable[E: SQLRecord](
    Streamable[E, BaseQuery[E, Select[tuple[E]]]], SQLDataBackend
):
    def stream(
        self, query: BaseQuery[E, Select[tuple[E]]], /
    ) -> AsyncEntityStreamable[E]:
        return SQLEntityStream(query, self.signpost)
