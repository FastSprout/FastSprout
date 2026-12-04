from __future__ import annotations

import functools
import inspect
import sys
from types import ModuleType
from typing import TYPE_CHECKING, Annotated

import pytest

from fastsprout.core import DependencyInjector, Depends, FastSproutError

if TYPE_CHECKING:
    from collections.abc import Mapping
    from typing import Self as NotImported


class Settings:
    def __init__(self, value: str = "default") -> None:
        self.value = value


class Public:
    field: Mapping[str, str]

    def __init__(self, settings: Settings = Depends()) -> None:
        self.settings = settings


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_injector_reads_constructor_not_facade_fields(asynchronous):
    injector = DependencyInjector()
    injector.dependency_providers[Settings] = lambda: Settings(value="module")
    facade = (
        await injector.aresolve(Depends(Public), Public)
        if asynchronous
        else injector.resolve(Depends(Public), Public)
    )
    assert facade.settings.value == "module"


async def test_class_provider_with_annotated_forward_reference():
    class ByInit:
        def __init__(self, settings: Annotated[Settings, Depends()]):
            self.settings = settings

    injector = DependencyInjector()
    injector.dependency_providers[Settings] = lambda: Settings(value="module")
    value = await injector.aresolve(Depends(ByInit), ByInit)
    assert value.settings.value == "module"


async def test_class_provider_does_not_evaluate_unrelated_return_annotation():
    class ByNew:
        settings: Settings

        def __new__(cls, settings: Settings = Depends()) -> NotImported:
            value = super().__new__(cls)
            value.settings = settings
            return value

    injector = DependencyInjector()
    injector.dependency_providers[Settings] = lambda: Settings(value="module")
    value = await injector.aresolve(Depends(ByNew), ByNew)
    assert value.settings.value == "module"


async def test_class_provider_inherits_constructor_from_another_namespace():
    namespace = {"Settings": Settings, "Depends": Depends}
    exec(
        "from __future__ import annotations\n"
        "class Base:\n"
        "    def __init__(self, settings: Settings = Depends()):\n"
        "        self.settings = settings\n",
        namespace,
    )
    base = namespace["Base"]
    assert isinstance(base, type)
    child = type("Child", (base,), {})

    injector = DependencyInjector()
    injector.dependency_providers[Settings] = lambda: Settings(value="module")
    value = await injector.aresolve(Depends(child), child)
    assert value.settings.value == "module"


async def test_class_with_custom_signature_can_use_postponed_annotation():
    class Custom:
        __signature__ = inspect.Signature(
            [
                inspect.Parameter(
                    "settings",
                    inspect.Parameter.KEYWORD_ONLY,
                    annotation="Settings",
                    default=Depends(),
                )
            ]
        )

        def __init__(self, **kwargs):
            self.settings = kwargs["settings"]

    injector = DependencyInjector()
    injector.dependency_providers[Settings] = lambda: Settings(value="module")
    value = await injector.aresolve(Depends(Custom), Custom)
    assert value.settings.value == "module"


async def test_class_provider_does_not_evaluate_unrelated_field_annotations():
    seen = []

    def annotation():
        seen.append("field evaluated")
        return str

    namespace = {"annotation": annotation}
    exec(
        compile(
            "class Public:\n"
            "    field: annotation()\n"
            "    def __init__(self): pass\n",
            "<field annotation>",
            "exec",
            dont_inherit=True,
        ),
        namespace,
    )
    seen.clear()
    public = namespace["Public"]
    await DependencyInjector().aresolve(Depends(public), public)
    assert seen == []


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
    assert value.settings.value == "module"


async def test_decorated_constructor_uses_original_annotation_namespace():
    decorator_namespace = {"wraps": functools.wraps}
    exec(
        "def decorate(function):\n"
        "    @wraps(function)\n"
        "    def wrapper(*args, **kwargs):\n"
        "        return function(*args, **kwargs)\n"
        "    return wrapper\n",
        decorator_namespace,
    )
    source_namespace = {
        "Settings": Settings,
        "Depends": Depends,
        "decorate": decorator_namespace["decorate"],
    }
    exec(
        "from __future__ import annotations\n"
        "class Public:\n"
        "    @decorate\n"
        "    def __init__(self, settings: Settings = Depends()):\n"
        "        self.settings = settings\n",
        source_namespace,
    )
    cls = source_namespace["Public"]
    assert callable(cls)
    injector = DependencyInjector()
    injector.dependency_providers[Settings] = lambda: Settings(value="module")
    value = await injector.aresolve(Depends(cls), cls)
    assert value.settings.value == "module"


async def test_inherited_constructor_resolves_its_defining_class_namespace():
    class Parent:
        class Dependency:
            pass

        def __init__(self, value: Dependency = Depends()) -> None:
            self.value = value

    class Child(Parent):
        class Dependency(Parent.Dependency):
            pass

    expected = Parent.Dependency()
    injector = DependencyInjector()
    injector.dependency_providers[Parent.Dependency] = lambda: expected
    value = await injector.aresolve(Depends(Child), Child)
    assert value.value is expected


async def test_inherited_new_resolves_its_defining_class_namespace():
    class Parent:
        class Dependency:
            pass

        value: Dependency

        def __new__(cls, value: Dependency = Depends()):
            instance = super().__new__(cls)
            instance.value = value
            return instance

    class Child(Parent):
        class Dependency(Parent.Dependency):
            pass

    expected = Parent.Dependency()
    injector = DependencyInjector()
    injector.dependency_providers[Parent.Dependency] = lambda: expected
    value = await injector.aresolve(Depends(Child), Child)
    assert value.value is expected


async def test_metaclass_call_resolves_its_defining_class_namespace():
    class Factory(type):
        class Dependency:
            pass

        def __call__(cls, value: Dependency = Depends()):
            instance = super().__call__()
            instance.value = value
            return instance

    class Product(metaclass=Factory):
        class Dependency:
            pass

    expected = Factory.Dependency()
    injector = DependencyInjector()
    injector.dependency_providers[Factory.Dependency] = lambda: expected
    value = await injector.aresolve(Depends(Product), Product)
    assert value.value is expected


async def test_constructor_does_not_use_missing_type_from_child_module(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    parent = ModuleType("constructor_test_parent")
    child = ModuleType("constructor_test_child")
    parent.__dict__["Depends"] = Depends
    exec(
        "from __future__ import annotations\n"
        "class Parent:\n"
        "    def __init__(self, value: Missing = Depends()):\n"
        "        self.value = value\n",
        parent.__dict__,
    )
    child.__dict__["Parent"] = parent.Parent
    exec("class Missing: pass\nclass Child(Parent): pass\n", child.__dict__)
    monkeypatch.setitem(sys.modules, parent.__name__, parent)
    monkeypatch.setitem(sys.modules, child.__name__, child)

    with pytest.raises(FastSproutError, match="Missing") as error:
        await DependencyInjector().aresolve(Depends(child.Child), child.Child)
    assert isinstance(error.value.__cause__, NameError)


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
