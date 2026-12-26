"""Check data service testing declarations before pytest starts."""

from pathlib import Path

import astroid

import fastsprout.dev.rules.testing as testing
from tests.tools.test_pylint import lint


def test_datas_test_configuration(package: Path) -> None:
    target = package / "test_example.py"
    source = (
        "from fastsprout.testing.actions import BaseTestDataS as Base\n"
        "from fastsprout.testing.core import given, pytest\n"
        "class TestEmpty(Base[object]): pass\n"
        "class TestAnnotations(Base[object]):\n"
        "    service: type\n"
        "    backend: object\n"
        "    sample: object\n"
        "    updated_sample: object\n"
        "class Common(Base[object]):\n"
        "    service = object\n"
        "    backend = object\n"
        "    sample = object()\n"
        "class TestInherited(Common):\n"
        "    updated_sample = object()\n"
        "class TestFixtures(Base[object]):\n"
        "    @given('a service')\n"
        "    def data_service(self): pass\n"
        "    @pytest.fixture\n"
        "    def entity(self): pass\n"
        "    @pytest.fixture\n"
        "    def updated_entity(self): pass\n"
        "class TestPytestFixture(Base[object]):\n"
        "    @pytest.fixture\n"
        "    def data_service(self): pass\n"
        "class TestOther: pass\n"
        "class TestAbstract(Base[object]):\n"
        "    __test__ = False\n"
        "from fastsprout.testing.core.steps import given as step\n"
        "class TestAliasedFixture(Base[object]):\n"
        "    @step('a service')\n"
        "    def data_service(self): pass\n"
        "def not_a_fixture(function): return function\n"
        "class TestWrongFixture(Base[object]):\n"
        "    @not_a_fixture\n"
        "    def data_service(self): pass\n"
    )
    target.write_text(source)

    diagnostics = lint(
        target, "--disable=all", "--enable=missing-datas-test-config"
    )

    lines = source.splitlines()
    assert diagnostics == (
        [
            (
                "missing-datas-test-config",
                lines.index("class TestEmpty(Base[object]): pass") + 1,
            )
        ]
        * 2
        + [
            (
                "missing-datas-test-config",
                lines.index("class TestAnnotations(Base[object]):") + 1,
            )
        ]
        * 2
        + [
            (
                "missing-datas-test-config",
                lines.index("class TestWrongFixture(Base[object]):") + 1,
            )
        ]
        * 2
    )


def test_disabled_field_constraint_checks(package: Path) -> None:
    target = package / "test_lengths.py"
    source = (
        "from fastsprout.testing.actions import BaseTestDataS as Base\n"
        "class TestInherited(Base[object]): pass\n"
        "class Disabled(Base[object]):\n"
        "    test_field_lengths = None\n"
        "class TestDisabled(Disabled): pass\n"
        "class TestRestored(Disabled):\n"
        "    def test_field_lengths(self):\n"
        "        lengths = [1, 2]\n"
        "        assert min(lengths) == 1\n"
        "class TestLocal(Base[object]):\n"
        "    test_field_lengths = None\n"
        "class TestEmpty(Base[object]):\n"
        "    def test_field_lengths(self): pass\n"
        "class TestDisabledNumbers(Base[object]):\n"
        "    test_field_numbers = None\n"
        "class TestDisabledInputs(Base[object]):\n"
        "    test_field_inputs = None\n"
        "from fastsprout.testing.core import pytest\n"
        "class TestSkipped(Base[object]):\n"
        "    @pytest.mark.skip(reason='disabled')\n"
        "    def test_field_lengths(self): assert True\n"
        "class TestOther:\n"
        "    test_field_lengths = None\n"
    )
    target.write_text(source)

    diagnostics = lint(
        target, "--disable=all", "--enable=disabled-field-constraint-test"
    )

    lines = source.splitlines()
    assert diagnostics == [
        (
            "disabled-field-constraint-test",
            lines.index("class TestDisabled(Disabled): pass") + 1,
        ),
        (
            "disabled-field-constraint-test",
            lines.index("class TestLocal(Base[object]):") + 1,
        ),
        (
            "disabled-field-constraint-test",
            lines.index("class TestEmpty(Base[object]):") + 1,
        ),
        (
            "disabled-field-constraint-test",
            lines.index("class TestDisabledNumbers(Base[object]):") + 1,
        ),
        (
            "disabled-field-constraint-test",
            lines.index("class TestDisabledInputs(Base[object]):") + 1,
        ),
        (
            "disabled-field-constraint-test",
            lines.index("class TestSkipped(Base[object]):") + 1,
        ),
    ]


def test_missing_or_unresolvable_field_checks_are_not_disabled() -> None:
    module = astroid.parse(
        "class Base: pass\nclass Duplicate(Base, Base): pass\n"
    )
    for owner in module.body:
        assert isinstance(owner, astroid.nodes.ClassDef)
        assert not testing.disabled_field_constraint_test(
            owner, "test_field_lengths"
        )
