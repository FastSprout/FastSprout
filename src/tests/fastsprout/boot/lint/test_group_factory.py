"""Check discoverable group factory annotations."""

from pathlib import Path

from tests.tools.test_pylint import lint


def test_factory_return_type_is_required(package: Path) -> None:
    source = package / "group_factory.py"
    source.write_text(
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class Parent: pass\n"
        "@rest\n"
        "class ItemsService(Parent): pass\n"
        "def missing(): return ItemsService()\n"
        "def wrong() -> Parent: return ItemsService()\n"
        "def correct() -> ItemsService: return ItemsService()\n"
        "def ordinary() -> int: return 1\n"
        "def dynamic(): return unknown()\n"
        "@rest\n"
        "class OrdersService:\n"
        "    a = Depends(missing)\n"
        "    b = Depends(wrong)\n"
        "    c = Depends(correct)\n"
        "    d = Depends(ordinary)\n"
        "    e = Depends(dynamic)\n"
        "    f = Depends()\n"
        "def forward() -> 'ItemsService': return ItemsService()\n"
        "def unresolved() -> 'Unknown': return ItemsService()\n"
        "@rest\n"
        "class QuotesService:\n"
        "    a = Depends(forward)\n"
        "    b = Depends(unresolved)\n"
        "not_a_service = Depends(missing)\n"
        "class Ordinary:\n"
        "    field = Depends(missing)\n"
        "def nested():\n"
        "    def helper(): return ItemsService()\n"
        "    return 1\n"
        "@rest\n"
        "class OtherService:\n"
        "    field = Depends(nested)\n"
    )
    assert lint(
        source, "--disable=all", "--enable=missing-group-factory-type"
    ) == [
        ("missing-group-factory-type", 13),
        ("missing-group-factory-type", 14),
    ]


def test_annotated_factory_return_type(package: Path) -> None:
    # given
    source = package / "annotated_factory.py"
    source.write_text(
        "from typing import Annotated as A\n"
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "class Parent: pass\n"
        "@rest\n"
        "class ItemsService(Parent): pass\n"
        "def valid() -> A[ItemsService, 'factory']: return ItemsService()\n"
        "def forward() -> A['ItemsService', 'factory']: return ItemsService()\n"
        "def invalid() -> A[Parent, 'factory']: return ItemsService()\n"
        "@rest\n"
        "class OrdersService:\n"
        "    a = Depends(valid)\n"
        "    b = Depends(forward)\n"
        "    c = Depends(invalid)\n"
        "def nested() -> A[A[ItemsService, 'inner'], 'outer']:\n"
        "    return ItemsService()\n"
        "def nested_bad() -> A[A[Parent, 'inner'], 'outer']:\n"
        "    return ItemsService()\n"
        "@rest\n"
        "class NestedService:\n"
        "    a = Depends(nested)\n"
        "    b = Depends(nested_bad)\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=missing-group-factory-type"
    )

    # then
    assert messages == [
        ("missing-group-factory-type", 14),
        ("missing-group-factory-type", 22),
    ]
