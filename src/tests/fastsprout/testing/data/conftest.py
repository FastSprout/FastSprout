from sqlmodel import Field as SQLField

from fastsprout.core import Field, ReadField
from fastsprout.data.backend.sql import SQLEntity, SQLSignpost


class CRM(SQLSignpost): ...


class ContextRecordEntity(SQLEntity[int]):
    id: ReadField[int] = SQLField(primary_key=True)
    name: Field[str] = SQLField(max_length=100)


class CRMRecordEntity(SQLEntity[int, CRM]):
    id: ReadField[int] = SQLField(primary_key=True)
