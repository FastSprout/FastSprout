"""Detect service annotations that cannot be resolved during activation."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


@pytest.mark.parametrize(
    ("future", "annotation"),
    [
        ("from __future__ import annotations\n", "PricesService"),
        ("", '"PricesService"'),
    ],
)
def test_local_service_annotation_is_reported(
    package: Path, future: str, annotation: str
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        future + "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade\n"
        "def make_catalog():\n"
        "    @rest\n"
        "    class PricesService: pass\n"
        "    class Catalog(Facade):\n"
        f"        prices: {annotation}\n"
        "    return Catalog\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=local-facade-service")

    # then
    assert messages == [("local-facade-service", 7 + bool(future))]


def test_module_level_and_existing_facade_fields_are_allowed(
    package: Path,
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from __future__ import annotations\n"
        "from fastsprout.interfaces.rest import rest\n"
        "from fastsprout.modular import Facade\n"
        "@rest\n"
        "class GlobalService: pass\n"
        "def make_catalog():\n"
        "    @rest\n"
        "    class LocalService: pass\n"
        "    class Catalog(Facade):\n"
        "        global_service: GlobalService\n"
        "        local_service: LocalService = LocalService()\n"
        "    return Catalog\n"
        "def make_another_catalog():\n"
        "    @rest\n"
        "    class LocalService: pass\n"
        "    class Catalog(Facade):\n"
        "        local_service: LocalService\n"
        "        def __init__(self):\n"
        "            self.local_service = LocalService()\n"
        "    return Catalog\n"
        "def make_typing_catalog():\n"
        "    class LocalData: pass\n"
        "    class Catalog(Facade):\n"
        "        data: LocalData\n"
        "        tags: list[str]\n"
        "    return Catalog\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=local-facade-service")

    # then
    assert not messages
