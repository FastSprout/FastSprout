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


def test_rest_operation_selection_requires_datas(package: Path) -> None:
    # given
    source = package / "rest_targets.py"
    source.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.rest import rest\n"
        "selected = rest(operations={'get'})\n"
        "class Ordinary: pass\n"
        "@selected\n"
        "class InvalidService(Ordinary): pass\n"
        "@rest(operations={'get'})\n"
        "async def invalid(): pass\n"
        "@selected\n"
        "class ValidService(DataS): pass\n"
        "@selected\n"
        "@rest.datas(int)\n"
        "class DecoratedService: pass\n"
        "@selected\n"
        "class UnknownService(UnknownBase): pass\n"
        "def undecorated(): pass\n"
        "@rest(operations=None)\n"
        "class UnselectedService: pass\n"
        "@rest(operations=unknown_operations)\n"
        "class DynamicService: pass\n"
        "@selected\n"
        "@unknown_decorator\n"
        "class DynamicTargetService: pass\n"
        "@rest.datas(int)\n"
        "@selected\n"
        "class WrongOrderService: pass\n"
        "class UnknownParent(UnknownBase): pass\n"
        "@selected\n"
        "class UnknownChildService(UnknownParent): pass\n"
    )

    # when
    messages = lint(
        source, "--disable=all", "--enable=invalid-rest-selection-target"
    )

    # then
    assert messages == [
        ("invalid-rest-selection-target", 5),
        ("invalid-rest-selection-target", 7),
        ("invalid-rest-selection-target", 25),
    ]
