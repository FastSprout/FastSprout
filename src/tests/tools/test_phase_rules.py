from pathlib import Path

import pytest

from fastsprout.testing.core import then, when

from .test_pylint import lint


class TestTestingPhases:
    @when("a BDD declaration is checked by Pylint")
    def diagnostics(
        self, package: Path, declaration: str
    ) -> list[tuple[str, int]]:
        path = package / "phases_case.py"
        path.write_text(
            "from fastsprout.testing.core import given, when, then\n"
            + declaration
            + "\n"
        )
        return lint(
            path,
            "--disable=all",
            "--enable=conflicting-test-phases,untyped-test-phase,"
            "redundant-test-phase-comment,combined-test-phase-comment",
        )

    @then("BDD declarations follow their phase and typing contracts")
    @pytest.mark.parametrize(
        "declaration, expected",
        [
            ("@given('context')\ndef context() -> int: return 1", []),
            (
                "@when('change')\nasync def changed(value: int) -> int: return value",
                [],
            ),
            (
                "@then('result')\ndef test_value(value: int) -> None: assert value == 1",
                [],
            ),
            (
                "class Cases:\n    @given('context')\n    def context(self) -> int: return 1",
                [],
            ),
            (
                "@given('context')\n@when('change')\ndef context() -> int: return 1",
                [("conflicting-test-phases", 4)],
            ),
            (
                "@given('context')\ndef context(): return 1",
                [("untyped-test-phase", 3)],
            ),
            (
                "@when('change')\ndef changed(value, /, *, count: int) -> int: return count",
                [("untyped-test-phase", 3)],
            ),
            (
                "@then('result')\ndef test_value(*items, **extras) -> None: pass",
                [("untyped-test-phase", 3), ("untyped-test-phase", 3)],
            ),
            (
                "@given('context')\ndef context() -> int:\n    # given\n    return 1",
                [("redundant-test-phase-comment", 4)],
            ),
            (
                "@then('result')\nasync def test_value() -> None:\n    # when / then\n    pass",
                [("combined-test-phase-comment", 4)],
            ),
            (
                "@given('context')\ndef context() -> str:\n    return '''\n    # given\n    '''",
                [],
            ),
            (
                "from fastsprout.testing.core import given as arrange\n@arrange('context')\ndef context(): return 1",
                [("untyped-test-phase", 4)],
            ),
            (
                "import fastsprout.testing.core as testing\n@testing.then('result')\ndef test_value(): pass",
                [("untyped-test-phase", 4)],
            ),
            (
                "from hypothesis import given\n@given()\ndef test_value():\n    # given\n    pass",
                [],
            ),
            (
                "def given(value): return value\n@given\ndef test_value():\n    # given\n    pass",
                [],
            ),
        ],
    )
    def test_declarations(
        self,
        diagnostics: list[tuple[str, int]],
        expected: list[tuple[str, int]],
    ) -> None:
        assert diagnostics == expected
