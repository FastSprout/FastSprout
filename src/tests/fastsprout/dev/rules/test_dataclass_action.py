"""Reject dataclasses used as action classes or services."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


@pytest.mark.parametrize(
    ("decorators", "base", "invalid"),
    [
        ("@model\n@action", "", True),
        ("@action\n@model", "", True),
        ("@model(slots=True)\n@api", "", True),
        ("@api\n@model(slots=True, weakref_slot=True)", "", True),
        ("@schema\n@action", "", True),
        ("@action\n@schema", "", True),
        ("@typed\n@api()", "", True),
        ("@pydantic_model", "(Service)", True),
        ("@schema", "(Action)", True),
        ("@schema", "", False),
        ("@model(slots=True)", "", False),
        ("@unrelated\n@action", "", False),
    ],
)
def test_dataclass_action(
    package: Path, decorators: str, base: str, invalid: bool
) -> None:
    # given
    source = package / "service.py"
    source.write_text(
        "from dataclasses import dataclass as model\n"
        "from pydantic.dataclasses import dataclass as pydantic_model\n"
        "from fastsprout.actions import Action, Service, action\n"
        "from fastsprout.core import dataclass as schema, typed_dataclass as typed\n"
        "from fastsprout.interfaces.rest import rest as api\n"
        f"{decorators}\n"
        f"class PricesService{base}: pass\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=dataclass-action")

    # then
    line = 7 if decorators.startswith(("@action", "@api")) else 6
    assert messages == ([("dataclass-action", line)] if invalid else [])


def test_inherited_dataclass_action(package: Path) -> None:
    # given
    source = package / "inherited.py"
    source.write_text(
        "from fastsprout.actions import Action, Service, action\n"
        "from fastsprout.core import dataclass\n"
        "@dataclass\n"
        "class PriceSchema: pass\n"
        "@action\n"
        "class PricesService(PriceSchema): pass\n"
        "class OrdersService(PriceSchema, Service): pass\n"
        "class PriceAction(PriceSchema, Action): pass\n"
        "class OtherSchema(PriceSchema): pass\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=dataclass-action")

    # then
    assert messages == [("dataclass-action", line) for line in (6, 7, 8)]


def test_configured_dataclass_alias(package: Path) -> None:
    # given
    source = package / "configured.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.core import dataclass\n"
        "configured = dataclass(kw_only=True)\n"
        "@configured\n"
        "@action\n"
        "class PricesService: pass\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=dataclass-action")

    # then
    assert messages == [("dataclass-action", 4)]
