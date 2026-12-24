"""Check data service testing declarations before pytest starts."""

from pathlib import Path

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
