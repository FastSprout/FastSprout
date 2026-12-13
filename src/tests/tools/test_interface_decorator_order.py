from pathlib import Path

import pytest

from .test_pylint import lint


@pytest.mark.parametrize(
    ("stack", "definition", "expected"),
    [
        (
            "@all_in\n@api.query\n@view\n@command",
            "class Prices: pass",
            [],
        ),
        (
            "@api.get('/prices')\n@all_in('all')",
            "async def prices(): pass",
            [("interface-decorator-order", 8)],
        ),
        (
            "@command\n@api.query",
            "async def prices(): pass",
            [("interface-decorator-order", 8)],
        ),
        (
            "@view\n@api",
            "class Prices: pass",
            [("interface-decorator-order", 8)],
        ),
        (
            "@tool.mcp\n@command",
            "def prices(): pass",
            [("interface-decorator-order", 8)],
        ),
        (
            "@command\n@interfaces.rest.query",
            "async def prices(): pass",
            [("interface-decorator-order", 8)],
        ),
        (
            "@api\n@unrelated\n@command",
            "def prices(): pass",
            [],
        ),
    ],
)
def test_interface_decorator_order(
    package: Path,
    stack: str,
    definition: str,
    expected: list[tuple[str, int]],
) -> None:
    # given
    path = package / "interface_order_case.py"
    path.write_text(
        "from fastsprout.interfaces.common import all_in\n"
        "from fastsprout.interfaces.rest import rest as api\n"
        "from fastsprout.interfaces import web as view\n"
        "from fastsprout.interfaces.cli import cli as command\n"
        "import fastsprout.interfaces.mcp as tool\n"
        "from application import rest as unrelated\n"
        "import fastsprout.interfaces as interfaces\n"
        f"{stack}\n{definition}\n"
    )

    # when
    diagnostics = lint(
        path, "--disable=all", "--enable=interface-decorator-order"
    )

    # then
    assert diagnostics == expected


@pytest.mark.parametrize(
    ("stack", "valid"),
    [
        ("@api.get('/prices')\n@api.query", True),
        ("@api.query\n@api.get('/prices')", True),
        ("@api.patch()\n@api.put('/prices')", True),
        ("@api.put('/prices')\n@api.patch()", True),
        ("@api.get('/prices')\n@api.post('/prices')", False),
        ("@api.delete()\n@api.patch()", False),
        ("@api.head()\n@api.get()", False),
        ("@api.options()\n@api.trace()", False),
        ("@api.connect()", True),
        ("@api.connect()\n@api.get()", False),
        ("@api.websocket()", True),
        ("@api.websocket()\n@api.get()", False),
        ("@api.query\n@api.post()", False),
        ("@api.get()\n@api.query\n@api.patch()", False),
    ],
)
def test_incompatible_rest_decorators(
    package: Path, stack: str, valid: bool
) -> None:
    # given
    path = package / "rest_stack_case.py"
    path.write_text(
        "from fastsprout.interfaces.rest import rest as api\n"
        f"{stack}\n"
        "async def prices(): pass\n"
    )

    # when
    diagnostics = lint(
        path, "--disable=all", "--enable=incompatible-rest-decorators"
    )

    # then
    assert diagnostics == (
        []
        if valid
        else [("incompatible-rest-decorators", 2 + stack.count("\n") + 1)]
    )


def test_shadowed_rest_alias_is_not_reported(package: Path) -> None:
    path = package / "shadowed_interface.py"
    path.write_text(
        "from fastsprout.interfaces.rest import rest as api\n"
        "api = custom_api\n"
        "@api.get()\n"
        "@api.post()\n"
        "def action(): pass\n"
    )

    assert (
        lint(
            path,
            "--disable=all",
            "--enable=interface-decorator-order,incompatible-rest-decorators",
        )
        == []
    )
