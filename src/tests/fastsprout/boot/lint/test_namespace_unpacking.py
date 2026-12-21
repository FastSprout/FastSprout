"""Check module ownership when declarations use unpacking."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


@pytest.mark.parametrize(
    ("assignment", "ambiguous"),
    [
        ("a, b = Module(A), Module(B)", True),
        ("[a, b] = [Module(A), Module(B)]", True),
        ("a, b = Module.from_namespace(__name__), Module(B)", True),
        ("modules = [Module(A), Module(B)]", False),
        ("a, b = Module(A), None", False),
        ("a, a = Module(A), Module(B)", False),
        ("a = Module(A)\na = Module(B)", False),
        ("a = Module(A)\na = None", False),
        ("a = b = Module(A)", False),
        ("a = b = Module(A)\nb = Module(B)", True),
        ("a = Module(A)\nold = a\na = Module(B)", True),
        ("a, b = Module(A), Module(B)\na, b = b, a", True),
    ],
)
def test_module_declarations_in_assignments(
    package: Path, assignment: str, ambiguous: bool
) -> None:
    source = package / "actions.py"
    source.write_text(
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade, Module\n"
        "class A(Facade): pass\n"
        "class B(Facade): pass\n"
        f"{assignment}\n"
        "@rest.query\n"
        "async def stats() -> None: pass\n"
    )

    assert lint(
        source, "--disable=all", "--enable=ambiguous-module-action"
    ) == (
        [("ambiguous-module-action", 7 + assignment.count("\n"))]
        if ambiguous
        else []
    )
