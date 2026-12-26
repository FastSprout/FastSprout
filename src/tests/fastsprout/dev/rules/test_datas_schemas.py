"""Check invalid DataS schemas before a service starts."""

from pathlib import Path

from tests.tools.test_pylint import lint


def test_static_datas_schemas(package: Path) -> None:
    source = package / "datas_schemas.py"
    code = """\
from fastsprout.actions import DataS
from fastsprout.core import BaseSchema, ReadDTO, Undefined
from fastsprout.data.entity import BaseEntity
from fastsprout.interfaces.rest import rest
class BookEntity(BaseEntity): pass
class BookRead(ReadDTO, BookEntity): pass
class BookInput(BaseSchema): pass
class Bad: pass
class Unknown(UnknownBase): pass
DataS.options(patch_schema=str)  # invalid
DataS.options(read_schema=str)  # invalid
DataS(BookEntity, read=42)  # invalid
DataS(BookEntity, create=Bad)  # invalid
DataS(BookEntity, update=[])  # invalid
DataS(BookEntity, patch=BookInput())  # invalid
@rest.datas(BookEntity, read_schema=Bad)  # invalid
class BooksService: pass
class BrokenService(DataS[BookEntity]):
    read_schema = str  # invalid
    create_schema: type = int  # invalid
    update_schema = []  # invalid
    patch_schema = Bad  # invalid
class Other:
    patch_schema = int
DataS.options(patch_schema=BookInput)
DataS.options(read_schema=BookRead)
DataS.options(read_schema=None)
DataS.options(patch_schema=None)
DataS.options(patch_schema=Undefined)
DataS(BookEntity, read=BookRead, create=BookInput, update=BookEntity)
@rest.datas(BookEntity, update_schema=None, patch_schema=BookInput)
class ValidService: pass
class DefaultsService(DataS[BookEntity]):
    patch_schema = None
    update_schema = BookInput
DataS(BookEntity, read=Unknown)
def configure(schema):
    DataS(BookEntity, patch=schema)
"""
    source.write_text(code)
    expected = [
        ("invalid-datas-schema", number)
        for number, line in enumerate(code.splitlines(), start=1)
        if line.endswith("# invalid")
    ]
    assert (
        lint(source, "--disable=all", "--enable=invalid-datas-schema")
        == expected
    )


def test_filter_schema_requires_a_validated_schema_class(package: Path) -> None:
    source = package / "filters.py"
    code = """\
from fastsprout.actions import DataS
from fastsprout.core import BaseSchema, Schema, Undefined
from fastsprout.data.entity import BaseEntity
class BookEntity(BaseEntity): pass
class FilterSchema(BaseSchema): pass
class BookFilterSchema(FilterSchema): pass
class PlainSchema(Schema): pass
class BooksService(DataS[BookEntity]):
    filter_schema = BookFilterSchema
class BrokenService(BooksService):
    filter_schema = BookFilterSchema()  # invalid
    filter_schema: type = str  # invalid
    filter_schema = PlainSchema  # invalid
    filter_schema = Undefined  # invalid
    filter_schema = {}  # invalid
    filter_schema = 42  # invalid
class DisabledService(BooksService):
    filter_schema = None
class Unrelated:
    filter_schema = str
"""
    source.write_text(code)
    assert lint(
        source, "--disable=all", "--enable=invalid-datas-filter-schema"
    ) == [
        ("invalid-datas-filter-schema", number)
        for number, line in enumerate(code.splitlines(), start=1)
        if line.endswith("# invalid")
    ]
