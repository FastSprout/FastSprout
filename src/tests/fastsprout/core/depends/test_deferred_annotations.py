from __future__ import annotations

import sys

import pytest

from fastsprout.core import DependencyInjector, Depends, FastSproutError


class Settings:
    def __init__(self, value: str = "default") -> None:
        self.value = value


@pytest.mark.skipif(
    sys.version_info < (3, 14),
    reason="Deferred annotations are new in Python 3.14",
)
async def test_class_provider_skips_unrelated_deferred_constructor_return_annotation():
    namespace = {"Settings": Settings, "Depends": Depends}
    exec(
        compile(
            "class ByNew:\n"
            "    def __new__(cls, settings: Settings = Depends()) -> NotImported:\n"
            "        value = super().__new__(cls)\n"
            "        value.settings = settings\n"
            "        return value\n",
            "<constructor annotation>",
            "exec",
            dont_inherit=True,
        ),
        namespace,
    )
    cls = namespace["ByNew"]
    assert callable(cls)
    injector = DependencyInjector()
    injector.dependency_providers[Settings] = lambda: Settings(value="module")
    value = await injector.aresolve(Depends(cls), cls)
    settings = vars(value)["settings"]
    assert isinstance(settings, Settings)
    assert settings.value == "module"


@pytest.mark.skipif(
    sys.version_info < (3, 14),
    reason="Deferred annotations are new in Python 3.14",
)
async def test_missing_deferred_constructor_type_raises_framework_error():
    namespace = {"Depends": Depends}
    exec(
        compile(
            "class Public:\n"
            "    def __init__(self, value: Missing = Depends()):\n"
            "        self.value = value\n",
            "<deferred annotation>",
            "exec",
            dont_inherit=True,
        ),
        namespace,
    )
    public = namespace["Public"]
    with pytest.raises(FastSproutError, match="Missing") as error:
        await DependencyInjector().aresolve(Depends(public), public)
    assert isinstance(error.value.__cause__, NameError)
