"""Public Boot imports preserve lightweight contract access."""

import subprocess
import sys
from pathlib import Path


def test_public_boot_does_not_eagerly_load_runtime() -> None:
    script = """
import sys
import fastsprout.boot as boot
from fastsprout.boot import Adapterable, Bootable, Hostable

assert not hasattr(boot, "unknown_attribute")
assert "fastsprout.boot.implementation" not in sys.modules

from fastsprout.boot import Boot
from fastsprout.boot.implementation import Boot as ConcreteBoot

assert Boot is ConcreteBoot
"""
    subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[4],
        check=True,
        timeout=10,
    )
