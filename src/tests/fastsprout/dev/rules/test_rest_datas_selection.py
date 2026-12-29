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
        "@rest.datas(operations={'bad'})\n"
        "class FirstService(DataS): pass\n"
        "@alias.datas(operations=['get'])\n"
        "class SecondService(DataS): pass\n"
        "@rest.datas(operations={'get', 'list'})\n"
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
        "selected = rest.datas(operations={'get'})\n"
        "class Ordinary: pass\n"
        "@selected\n"
        "class InvalidService(Ordinary): pass\n"
        "@rest.datas(operations={'get'})\n"
        "async def invalid(): pass\n"
        "@selected\n"
        "class ValidService(DataS): pass\n"
        "@selected\n"
        "class UnknownService(UnknownBase): pass\n"
        "def undecorated(): pass\n"
        "@rest.datas(operations=unknown_operations)\n"
        "class DynamicService: pass\n"
        "@selected\n"
        "@unknown_decorator\n"
        "class DynamicTargetService: pass\n"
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
        ("invalid-rest-selection-target", 14),
    ]


def test_selection_rejects_plain_services_across_interfaces(
    package: Path,
) -> None:
    source = package / "plain.py"
    names = ("cli", "tui", "grpc", "mcp", "web", "rest")
    source.write_text(
        "".join(
            f"from fastsprout.interfaces.{name} import {name}\n"
            f"@{name}.datas(operations={{'get'}})\n"
            f"class {name.title()}Service: pass\n"
            for name in names
        )
    )
    assert lint(
        source, "--disable=all", "--enable=invalid-rest-selection-target"
    ) == [
        ("invalid-rest-selection-target", i * 3 + 2) for i in range(len(names))
    ]


def test_group_operations(package: Path) -> None:
    source = package / "groups.py"
    source.write_text(
        "from fastsprout.actions import DataS\n"
        "from fastsprout.interfaces.common import all_in\n"
        "from fastsprout.interfaces.rest import rest\n"
        "@all_in.datas('network', operations={'list'}, exclude={'mcp'})\n"
        "@all_in.datas('console', operations={'get'})\n"
        "@rest.datas(operations={'get'})\n"
        "class BooksService(DataS[BookEntity]): pass\n"
        "@all_in.datas(operations={'list'})\n"
        "@all_in.datas('network', operations={'get'})\n"
        "class DuplicateService(DataS[BookEntity]): pass\n"
        "@all_in.datas('console', exclude={'rest'}, operations={'get'})\n"
        "class InvalidService(DataS[BookEntity]): pass\n"
        "@all_in.datas('messaging', operations={'get'})\n"
        "class EventsService(DataS[BookEntity]): pass\n"
        "@all_in.datas(operations={'bad'})\n"
        "class PlainService: pass\n"
        "@all_in.datas(group, operations={'get'})\n"
        "class DynamicService(DataS[BookEntity]): pass\n"
        "@all_in.datas(exclude={name}, operations={'get'})\n"
        "class DynamicExcludeService(DataS[BookEntity]): pass\n"
    )
    assert lint(
        source,
        "--disable=all",
        "--enable=invalid-rest-selection-target,rest-datas-declaration,invalid-datas-operations",
    ) == [
        ("rest-datas-declaration", 10),
        ("rest-datas-declaration", 12),
        ("rest-datas-declaration", 14),
        ("invalid-rest-selection-target", 15),
        ("invalid-datas-operations", 15),
    ]
