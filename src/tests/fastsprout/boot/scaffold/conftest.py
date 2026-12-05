"""Project cases shared by generator and generated-package checks."""

from pathlib import Path

import pytest

from fastsprout.boot.scaffold import generate_module
from fastsprout.core import dataclass


@dataclass(frozen=True)
class ModuleCase:
    package: str
    facade: str
    docs: bool


@pytest.fixture(
    params=[
        ModuleCase("service_alpha", "ServiceAlphaFacade", False),
        ModuleCase("billing", "BillingFacade", True),
    ]
)
def module_case(request: pytest.FixtureRequest) -> ModuleCase:
    assert isinstance(request.param, ModuleCase)
    return request.param


@pytest.fixture
def project(tmp_path: Path, module_case: ModuleCase) -> Path:
    return generate_module(
        module_case.package,
        tmp_path / module_case.package,
        distribution="acme-" + module_case.package.replace("_", "-"),
        docs=module_case.docs,
        lock=False,
    )
