"""Check where constants, types, schemas, entities, and services are declared."""

from pathlib import Path

import pytest

from .test_pylint import lint


@pytest.mark.parametrize("filename", ["consts.py", "prices_consts.py"])
def test_constants_are_allowed_in_constant_files(
    package: Path, filename: str
) -> None:
    path = package / filename
    path.write_text("LIMIT = 5\n")
    assert lint(path, "--disable=all", "--enable=constant-file") == []


def test_constants_are_reported_outside_constant_files(package: Path) -> None:
    path = package / "prices.py"
    path.write_text(
        "LIMIT = 5\n__all__ = []\nlocal = 1\nLOW, HIGH = (1, 2)\n"
        "from typing import ClassVar, Final\nminimum: Final[int] = 0\n"
        "class Cache:\n    limit: ClassVar[Final[int]] = 3\n"
        "    def reset(self) -> None:\n        self.LIMIT: int = 0\n"
    )
    assert lint(path, "--disable=all", "--enable=constant-file") == [
        ("constant-file", 1),
        ("constant-file", 4),
        ("constant-file", 4),
        ("constant-file", 6),
        ("constant-file", 8),
    ]


def test_enum_members_stay_in_their_enum(package: Path) -> None:
    path = package / "status.py"
    path.write_text(
        "from enum import StrEnum\n"
        "class Status(StrEnum):\n"
        "    ACTIVE = 'active'\n"
        "    ARCHIVED = 'archived'\n"
        "LIMIT = 5\n"
    )
    assert lint(path, "--disable=all", "--enable=constant-file") == [
        ("constant-file", 5)
    ]


@pytest.mark.parametrize("filename", ["types.py", "price_type.py"])
def test_types_are_allowed_in_type_files(package: Path, filename: str) -> None:
    path = package / filename
    path.write_text(
        "from typing import TypeAlias, TypeVar\n"
        "T = TypeVar('T')\n"
        "Price: TypeAlias = int\n"
        "type Cost = int\n"
    )
    assert lint(path, "--disable=all", "--enable=type-file") == []


def test_types_are_reported_without_mistaking_them_for_constants(
    package: Path,
) -> None:
    path = package / "prices.py"
    path.write_text(
        "from typing import NewType, TypeAlias, TypeAliasType, TypeVar\n"
        "T = TypeVar('T')\n"
        "Price: TypeAlias = int\n"
        "type Cost = int\n"
        "Amount = int\n"
        "OrderId = NewType('OrderId', int)\n"
        "AmountOrText = int | str\n"
        "Label = TypeAliasType('Label', str)\n"
    )
    assert lint(path, "--disable=all", "--enable=type-file,constant-file") == [
        ("type-file", 2),
        ("type-file", 3),
        ("type-file", 4),
        ("type-file", 5),
        ("type-file", 6),
        ("type-file", 7),
        ("type-file", 8),
    ]


@pytest.mark.parametrize(
    ("symbol", "value"),
    [
        ("TypeVar", "Factory('T', default=int)"),
        ("ParamSpec", "Factory('T')"),
        ("TypeAliasType", "Factory('T', int)"),
    ],
)
def test_typing_extensions_factories_are_types(
    package: Path, symbol: str, value: str
) -> None:
    path = package / "prices.py"
    path.write_text(
        f"from typing_extensions import {symbol} as Factory\nT = {value}\n"
    )
    assert lint(path, "--disable=all", "--enable=type-file,constant-file") == [
        ("type-file", 2)
    ]


@pytest.mark.parametrize("filename", ["type.py", "price_types.py"])
def test_type_file_names_match_the_convention(
    package: Path, filename: str
) -> None:
    path = package / filename
    path.write_text("type Cost = int\n")
    assert lint(path, "--disable=all", "--enable=type-file") == [
        ("type-file", 1)
    ]


def test_local_declarations_and_unresolved_annotations(package: Path) -> None:
    path = package / "prices.py"
    path.write_text(
        "unresolved: Missing = None\n"
        "def function():\n"
        "    LIMIT = 5\n"
        "    class PricesService: pass\n"
        "    page_schema = str\n"
    )
    assert lint(
        path,
        "--disable=all",
        "--enable=type-file,constant-file,service-file",
    ) == [("constant-file", 3), ("service-file", 4)]


@pytest.mark.parametrize(
    "filename",
    [
        "src/fastsprout/core/dto/base.py",
        "src/fastsprout/actions/service/datas/types.py",
        "src/fastsprout/core/event.py",
    ],
)
def test_non_schema_framework_types_keep_their_own_names(filename: str) -> None:
    root = Path(__file__).resolve().parents[3]
    assert lint(root / filename, "--disable=all", "--enable=schema-file") == []


@pytest.mark.parametrize(
    ("name", "base", "good_file", "message"),
    [
        ("OrderSchema", "BaseSchema", "orders_schemas.py", "schema-file"),
        ("OrderEntity", "BaseEntity[int]", "orders_entities.py", "entity-file"),
        ("OrdersService", "object", "orders_service.py", "service-file"),
    ],
)
def test_classes_are_declared_in_matching_files(
    package: Path, name: str, base: str, good_file: str, message: str
) -> None:
    source = (
        "from fastsprout.core import BaseSchema\n"
        "from fastsprout.data.entity import BaseEntity\n"
        f"class {name}({base}): pass\n"
    )
    misplaced = package / "orders.py"
    misplaced.write_text(source)
    correct = package / good_file
    correct.write_text(source)

    assert lint(misplaced, "--disable=all", f"--enable={message}") == [
        (message, 3)
    ]
    assert lint(correct, "--disable=all", f"--enable={message}") == []


def test_typed_dataclass_schema_requires_a_schema_file(package: Path) -> None:
    path = package / "orders.py"
    path.write_text(
        "from fastsprout.core import Schema, dataclass\n"
        "@dataclass\n"
        "class OrderSchema(Schema):\n"
        "    quantity: int\n"
    )
    assert lint(path, "--disable=all", "--enable=schema-file") == [
        ("schema-file", 3)
    ]
