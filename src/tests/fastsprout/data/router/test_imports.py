import builtins
import subprocess
import sys
from importlib.util import module_from_spec, spec_from_file_location

import pytest

import fastsprout.data as data
import fastsprout.data.router.implementation.datar as datar
from fastsprout.data.router.exceptions import NoBackendError
from fastsprout.testing.core import given, then, when

from .conftest import ItemEntity


class TestOptionalSQLDependencies:
    @given("an interpreter with a failed transitive SQL dependency")
    def client(self) -> str:
        return """
import sys
from collections.abc import Sequence
from importlib.abc import MetaPathFinder
from importlib.machinery import ModuleSpec
from types import ModuleType

class MissingDependency(MetaPathFinder):
    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None = None,
        target: ModuleType | None = None,
    ) -> ModuleSpec | None:
        if fullname == sys.argv[1]:
            raise ModuleNotFoundError(
                'A transitive dependency is missing',
                name='missing_transitive_dependency',
            )
        return None

sys.meta_path.insert(0, MissingDependency())
try:
    import fastsprout.data
except ModuleNotFoundError as error:
    print(error.name)
else:
    raise AssertionError('Unexpected dependency errors must propagate')
"""

    @when("DataR or the relationship integration imports that dependency")
    def imported(
        self, client: str, module: str
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-c", client, module],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )

    @pytest.mark.parametrize(
        "module",
        ["fastsprout.data.backend.sql", "fastsprout.data.relationship"],
    )
    @then("only explicitly optional dependencies may be suppressed")
    def test_transitive_import_failure(
        self, imported: subprocess.CompletedProcess[str]
    ) -> None:
        assert imported.returncode == 0, imported.stderr
        assert imported.stdout.strip() == "missing_transitive_dependency"


@pytest.mark.parametrize("dependency", ["sqlalchemy", "sqlmodel", "transitive"])
def test_optional_sql_exports(
    monkeypatch: pytest.MonkeyPatch, dependency: str
) -> None:
    load = builtins.__import__

    def without_dependency(name: str, *args, **kwargs):
        if name == "fastsprout.data.backend.sql":
            raise ModuleNotFoundError(name=dependency)
        # pylint: disable-next=lazy-import
        return load(name, *args, **kwargs)

    assert data.__file__ is not None
    spec = spec_from_file_location(data.__name__, data.__file__)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    with monkeypatch.context() as environment:
        environment.setattr(builtins, "__import__", without_dependency)
        if dependency == "transitive":
            with pytest.raises(ModuleNotFoundError) as error:
                spec.loader.exec_module(module)
            assert error.value.name == dependency
        else:
            spec.loader.exec_module(module)
            assert module.DataR is datar.DataR
            assert {"sql", "Relationship"}.isdisjoint(module.__all__)


def test_data_router_imports_without_optional_sql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    load = builtins.__import__

    def without_sql(name: str, *args, **kwargs):
        if name == "fastsprout.data.backend.sql":
            raise ModuleNotFoundError("SQL is not installed", name="sqlalchemy")
        # Delegate to the original hook for every installed dependency.
        # pylint: disable-next=lazy-import
        return load(name, *args, **kwargs)

    spec = spec_from_file_location(
        "fastsprout.data.router.implementation.without_sql", datar.__file__
    )
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    with monkeypatch.context() as environment:
        environment.setattr(builtins, "__import__", without_sql)
        spec.loader.exec_module(module)

    with pytest.raises(NoBackendError, match="Not found backend"):
        module.backend_of(ItemEntity)
