"""Check action-group and slotted dataclass decorator order."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


@pytest.mark.parametrize(
    ("decorators", "invalid"),
    [
        ("@model(slots=True)\n@action", True),
        ("@dc.dataclass(slots=True)\n@api", True),
        ("@model(slots=True)\n@api()", True),
        ("@action\n@model(slots=True)", False),
        ("@api\n@dc.dataclass(slots=True)", False),
        ("@model\n@action", False),
        ("@model(slots=False)\n@action", False),
        ("@model(slots=True, weakref_slot=False)\n@action", True),
        ("@model(slots=True, weakref_slot=True)\n@action", False),
        ("@model(slots=True, weakref_slot=setting)\n@action", False),
        ("@model(slots=True, **options)\n@action", False),
        ("@model(slots=True)", False),
        ("@unrelated(slots=True)\n@action", False),
    ],
)
def test_slotted_dataclass_order(
    package: Path, decorators: str, invalid: bool
) -> None:
    # given
    source = package / "service.py"
    source.write_text(
        "import dataclasses as dc\n"
        "from dataclasses import dataclass as model\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.interfaces.rest import rest as api\n"
        f"{decorators}\n"
        "class PricesService: pass\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=slotted-dataclass-order")

    # then
    assert messages == ([("slotted-dataclass-order", 5)] if invalid else [])
