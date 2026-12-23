"""Adapter selection and Boot composition retain their public contracts."""

import subprocess
import sys
from pathlib import Path

from tests.type_checking import TypeChecker


def test_typing(type_checker: TypeChecker) -> None:
    # given
    source = Path(__file__).with_name("typing.py.txt")

    # then
    type_checker.check(source)


def test_rest_selection_typing(type_checker: TypeChecker) -> None:
    # given
    source = Path(__file__).with_name("rest_selection_typing.py.txt")

    # then
    type_checker.check(source)


def test_public_boot_loads_runtime_only_on_access() -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import asyncio, sys\n"
                "from fastsprout.boot import Adapterable, Bootable, Hostable\n"
                "assert 'fastsprout.boot.implementation' not in sys.modules\n"
                "from fastsprout.boot import Boot\n"
                "from fastsprout.boot.implementation import Boot as RuntimeBoot\n"
                "assert Boot is RuntimeBoot\n"
                "assert asyncio.run(Boot().run()) is None\n"
                "assert 'fastsprout.boot.cli' not in sys.modules\n"
            ),
        ],
        check=True,
    )
