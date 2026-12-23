"""Document schemas named in generic service declarations."""

import sys
from pathlib import Path

import pytest

from fastsprout.boot import Boot
from fastsprout.boot.implementation.documentation_export import documentation
from fastsprout.interfaces.rest import Rest
from fastsprout.modular import Module

from .conftest import load_installed_module


@pytest.mark.parametrize("as_facade", [False, True])
def test_inherited_datas_entity_is_documented_without_starting_service(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, as_facade: bool
) -> None:
    # given
    suffix = "facade" if as_facade else "namespace"
    contract_name = f"generic_doc_contract_{suffix}"
    service_name = f"generic_doc_service_{suffix}"
    for name in (contract_name, service_name):
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.syspath_prepend(str(tmp_path))
    (tmp_path / f"{contract_name}.py").write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.core import UUID, Field, ReadField\n"
        "from fastsprout.data.backend.sql import SQLEntity\n"
        "from fastsprout.data.backend.sql.helpers import PrimaryKey\n"
        "class BookEntity(SQLEntity[UUID]):\n"
        f"    __tablename__ = 'generic_doc_books_{suffix}'\n"
        "    id: ReadField[UUID] = PrimaryKey('id')\n"
        "    title: Field[str]\n"
        "class BaseBooksService(DataS[BookEntity]):\n"
        "    def __init__(self): raise AssertionError('must not instantiate')\n"
    )
    (tmp_path / f"{service_name}.py").write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module\n"
        f"from {contract_name} import BaseBooksService\n"
        "@rest\nclass BooksService(BaseBooksService): ...\n"
        "BooksService.__orig_bases__ = None\n"
        "class LibraryFacade(Facade):\n    books: BooksService\n"
        "module = Module(LibraryFacade)\n"
    )
    api = Rest()
    api.include(
        load_installed_module(service_name).module
        if as_facade
        else Module.from_namespace(service_name)
    )

    # when
    reference = documentation(Boot(api))
    without_services = documentation(Boot(api), services=False)

    # then
    assert f"::: {service_name}.BooksService\n" in reference
    assert reference.count(f"::: {contract_name}.BookEntity\n") == 1
    assert f"::: {service_name}.BooksService\n" not in without_services
    assert without_services.count(f"::: {contract_name}.BookEntity\n") == 1


def test_datas_option_schemas_are_documented_without_starting_service(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # given
    monkeypatch.syspath_prepend(str(tmp_path))
    (tmp_path / "options_doc_contract.py").write_text(
        "from fastsprout.core import BaseSchema, UUID, Field, ReadField\n"
        "from fastsprout.data.backend.sql import SQLEntity\n"
        "from fastsprout.data.backend.sql.helpers import PrimaryKey\n"
        "class BookEntity(SQLEntity[UUID]):\n"
        "    __tablename__ = 'options_doc_books'\n"
        "    id: ReadField[UUID] = PrimaryKey('id')\n"
        "    title: Field[str]\n"
        "class BookReadSchema(BaseSchema): title: str\n"
        "class BookCreateSchema(BaseSchema): title: str\n"
        "class BookUpdateSchema(BaseSchema): title: str\n"
        "class BookPatchSchema(BaseSchema): title: str\n"
    )
    (tmp_path / "options_doc_service.py").write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module\n"
        "from options_doc_contract import (BookEntity, BookReadSchema, "
        "BookCreateSchema, BookUpdateSchema, BookPatchSchema)\n"
        "@rest\nclass BooksService(DataS[BookEntity]):\n"
        "    config = DataS.options(read_schema=BookReadSchema, "
        "create_schema=BookCreateSchema, update_schema=BookUpdateSchema, "
        "patch_schema=BookPatchSchema)\n"
        "    def __init__(self): raise AssertionError('must not instantiate')\n"
        "class LibraryFacade(Facade): books: BooksService\n"
        "module = Module(LibraryFacade)\n"
    )
    api = Rest()
    api.include(load_installed_module("options_doc_service").module)

    # when
    reference = documentation(Boot(api))
    without_services = documentation(Boot(api), services=False)

    # then
    for name in (
        "BookEntity",
        "BookReadSchema",
        "BookCreateSchema",
        "BookUpdateSchema",
        "BookPatchSchema",
    ):
        directive = f"::: options_doc_contract.{name}\n"
        assert reference.count(directive) == 1
        assert without_services.count(directive) == 1
