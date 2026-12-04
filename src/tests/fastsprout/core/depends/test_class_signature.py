from __future__ import annotations

import inspect
from typing import TYPE_CHECKING, Annotated

import pytest

from fastsprout.core import DependencyInjector, Depends, FastSproutError

from .test_class_annotations import Settings

if TYPE_CHECKING:
    from typing import Self as NotImported

dependency_marker = Depends


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("falsy", [False, True])
async def test_explicit_provider_does_not_need_type_only_annotation(
    asynchronous: bool,
    falsy: bool,
) -> None:
    class Provider:
        def __bool__(self) -> bool:
            return not falsy

        def __call__(self) -> str:
            return "configured"

    provide = Provider()

    class Public:
        def __init__(self, value: NotImported = Depends(provide)) -> None:
            self.value = value

    injector = DependencyInjector()
    result = (
        await injector.aresolve(Depends(Public), Public)
        if asynchronous
        else injector.resolve(Depends(Public), Public)
    )
    assert result.value == "configured"


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_explicit_provider_does_not_hide_missing_implicit_dependency(
    asynchronous: bool,
) -> None:
    def provide() -> str:
        return "configured"

    class Public:
        def __init__(
            self,
            first: NotImported = Depends(provide),
            second: NotImported = Depends(),
        ) -> None:
            self.values = first, second

    injector = DependencyInjector()
    with pytest.raises(FastSproutError, match="NotImported") as error:
        if asynchronous:
            await injector.aresolve(Depends(Public), Public)
        else:
            injector.resolve(Depends(Public), Public)
    assert isinstance(error.value.__cause__, NameError)


async def test_explicit_annotation_preserves_other_dependencies() -> None:
    class Public:
        def __init__(
            self,
            first: NotImported = Depends(lambda: "configured"),
            second: Settings = Depends(),
        ) -> None:
            self.values = first, second

    settings = Settings(value="module")
    injector = DependencyInjector()
    injector.dependency_providers[Settings] = lambda: settings

    value = await injector.aresolve(Depends(Public), Public)
    assert value.values == ("configured", settings)


async def test_annotation_fallback_does_not_evaluate_others_twice() -> None:
    namespace = {"Depends": Depends, "seen": []}
    exec(
        "from __future__ import annotations\n"
        "def annotation():\n"
        "    seen.append('evaluated')\n"
        "    return str\n"
        "class Public:\n"
        "    def __init__(self, a: annotation(), b: Missing = Depends(lambda: 1)):\n"
        "        self.a, self.b = a, b\n",
        namespace,
    )
    public = namespace["Public"]
    assert callable(public)
    result = await DependencyInjector().ainject(public, ("value",), {})
    assert result.arguments == {"a": "value", "b": 1}
    assert namespace["seen"] == ["evaluated"]


async def test_custom_signature_skips_uninspectable_metaclass_call():
    class Factory(type):
        def __call__(cls, **kwargs):
            return super().__call__(**kwargs)

    Factory.__call__.__dict__["__signature__"] = object()

    class Custom(metaclass=Factory):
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


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_inherited_metaclass_call_uses_defining_namespace(
    asynchronous: bool,
) -> None:
    # given
    class ParentFactory(type):
        class Dependency:
            pass

        def __call__(cls, value: Dependency = Depends()):
            instance = super().__call__()
            instance.value = value
            return instance

    class ChildFactory(ParentFactory):
        class Dependency(ParentFactory.Dependency):
            pass

    class Product(metaclass=ChildFactory):
        pass

    expected = ParentFactory.Dependency()
    injector = DependencyInjector()
    injector.dependency_providers[ParentFactory.Dependency] = lambda: expected

    # when
    value = (
        await injector.aresolve(Depends(Product), Product)
        if asynchronous
        else injector.resolve(Depends(Product), Product)
    )

    # then
    assert value.value is expected


async def test_missing_annotated_dependency_is_required() -> None:
    # given
    class Public:
        def __init__(
            self,
            value: Annotated[NotImported | None, dependency_marker()] = None,
        ) -> None:
            self.value = value

    # when
    with pytest.raises(FastSproutError, match="NotImported") as error:
        await DependencyInjector().aresolve(Depends(Public), Public)

    # then
    assert isinstance(error.value.__cause__, NameError)


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("keyword", [False, True])
async def test_supplied_argument_with_unavailable_type(
    asynchronous: bool, keyword: bool
) -> None:
    # given
    class Public:
        def __init__(
            self,
            value: NotImported,
            settings: Settings = Depends(),
        ) -> None:
            self.value = value
            self.settings = settings

    settings = Settings(value="module")
    injector = DependencyInjector()
    injector.dependency_providers[Settings] = lambda: settings
    args, kwargs = (
        ((), {"value": "provided"}) if keyword else (("provided",), {})
    )

    # when
    bound = (
        await injector.ainject(Public, args, kwargs)
        if asynchronous
        else injector.inject(Public, args, kwargs)
    )
    value = Public(*bound.args, **bound.kwargs)

    # then
    assert value.value == "provided"
    assert value.settings is settings


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_supplied_annotated_dependency_takes_precedence(
    asynchronous: bool,
) -> None:
    # given
    class Public:
        def __init__(
            self,
            value: Annotated[NotImported | None, Depends()] = None,
        ) -> None:
            self.value = value

    injector = DependencyInjector()

    # when
    bound = (
        await injector.ainject(Public, ("provided",), {})
        if asynchronous
        else injector.inject(Public, ("provided",), {})
    )

    # then
    assert bound.arguments["value"] == "provided"


@pytest.mark.parametrize("asynchronous", [False, True])
async def test_supplied_argument_does_not_hide_other_missing_dependency(
    asynchronous: bool,
) -> None:
    # given
    class Public:
        def __init__(
            self,
            value: NotImported,
            missing: NotImported = Depends(),
        ) -> None:
            self.value = value
            self.missing = missing

    injector = DependencyInjector()

    # when
    with pytest.raises(FastSproutError, match="NotImported") as error:
        if asynchronous:
            await injector.ainject(Public, ("provided",), {})
        else:
            injector.inject(Public, ("provided",), {})

    # then
    assert isinstance(error.value.__cause__, NameError)


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize("nested", [False, True])
async def test_resolved_class_annotations_are_evaluated_once(
    asynchronous: bool, nested: bool
) -> None:
    # given
    namespace = {"Depends": Depends, "seen": []}
    exec(
        "from __future__ import annotations\n"
        "def annotation():\n"
        "    seen.append('evaluated')\n"
        "    return str\n"
        "class Public:\n"
        "    def __init__(self, a: annotation() = Depends(lambda: 'value'), "
        "b: Missing = Depends(lambda: 1)):\n"
        "        self.values = a, b\n"
        "class Parent:\n"
        "    def __init__(self, child: Public = Depends()):\n"
        "        self.child = child\n",
        namespace,
    )
    public = namespace["Parent" if nested else "Public"]
    assert callable(public)
    injector = DependencyInjector()

    # when
    value = (
        await injector.aresolve(Depends(public), public)
        if asynchronous
        else injector.resolve(Depends(public), public)
    )

    # then
    if nested:
        value = value.child
    assert value.values == ("value", 1)
    assert namespace["seen"] == ["evaluated"]
