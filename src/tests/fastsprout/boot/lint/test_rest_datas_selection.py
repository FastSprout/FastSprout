"""Check REST DataS operation selection."""

from pathlib import Path

from tests.tools.test_pylint import lint


def test_invalid_rest_operation_selection(package: Path) -> None:
    # given
    source = package / "rest_operations.py"
    source.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.rest import rest\n"
        "alias = rest\n"
        "@rest(operations={'bad'})\n"
        "class FirstService(DataS): pass\n"
        "@alias(operations=['get'])\n"
        "class SecondService(DataS): pass\n"
        "@rest(operations={'get', 'list'})\n"
        "class ThirdService(DataS): pass\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=invalid-datas-operations"
    )

    # then
    assert messages == [
        ("invalid-datas-operations", 4),
        ("invalid-datas-operations", 6),
    ]
