"""Check yielding dependencies in action declarations."""

from pathlib import Path

from tests.tools.test_pylint import lint


def test_configured_service_action_without_static_inference(
    package: Path,
) -> None:
    source = package / "configured_service.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "@rest\n"
        "class ItemsService:\n"
        "    @action(dependencies=[Depends(resource)])\n"
        "    async def stream(self): return items()\n"
        "@rest\n"
        "class ChildService(ItemsService): pass\n"
        "def replace(function): return None\n"
        "@rest\n"
        "class DynamicService:\n"
        "    def __getattribute__(self, name): return None\n"
        "    @action(dependencies=[Depends(resource)])\n"
        "    async def stream(self): return items()\n"
        "@rest\n"
        "class WrappedService:\n"
        "    @replace\n"
        "    @action(dependencies=[Depends(resource)])\n"
        "    async def stream(self): return items()\n"
        "async def consume():\n"
        "    await ItemsService().stream()\n"
        "    await ChildService().stream()\n"
        "    await DynamicService().stream()\n"
        "    await WrappedService().stream()\n"
    )

    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    assert messages == [
        ("unmanaged-yield-stream", 24),
        ("unmanaged-yield-stream", 25),
    ]


def test_decorator_dependencies_on_direct_calls(package: Path) -> None:
    # given
    source = package / "stream_decorator.py"
    source.write_text(
        "from fastsprout.actions import action as operation\n"
        "from fastsprout.core import Depends, Middleware\n"
        "from fastsprout.interfaces.rest import rest\n"
        "def resource(): yield 1\n"
        "def plain(): return 1\n"
        "async def items(): yield 1\n"
        "@operation(dependencies=[Depends(resource)])\n"
        "async def stream(value=1): return items()\n"
        "@operation(dependencies=(Middleware(resource),))\n"
        "async def middleware(): return items()\n"
        "@operation(dependencies=[Depends(plain)])\n"
        "async def safe(): return items()\n"
        "@operation(dependencies=[Depends(resource)])\n"
        "async def managed(): yield 1\n"
        "@rest\n"
        "class ItemsService:\n"
        "    @operation(dependencies=[Depends(resource)])\n"
        "    async def stream(self): return items()\n"
        "async def consume(args):\n"
        "    await stream(2)\n"
        "    await stream(*args)\n"
        "    await middleware()\n"
        "    await safe()\n"
        "    managed()\n"
        "    await ItemsService().stream()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [
        ("unmanaged-yield-stream", 20),
        ("unmanaged-yield-stream", 21),
        ("unmanaged-yield-stream", 22),
        ("unmanaged-yield-stream", 25),
    ]


def test_unknown_decorator_dependencies_are_not_guessed(package: Path) -> None:
    # given
    source = package / "unknown_decorators.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "dependencies = [Depends(resource)]\n"
        "@action(dependencies=dependencies)\n"
        "async def dynamic(): return items()\n"
        "@action(dependencies=[Depends(resource)])\n"
        "async def unused(): return items()\n"
        "first = second\n"
        "second = first\n"
        "@action(dependencies=[first])\n"
        "async def cycle(): return items()\n"
        "marker = Depends(resource)\n"
        "marker = None\n"
        "@action(dependencies=[marker])\n"
        "async def reassigned(): return items()\n"
        "async def consume():\n"
        "    await dynamic()\n"
        "    await cycle()\n"
        "    await reassigned()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert not messages


def test_yield_dependency_marker_aliases(package: Path) -> None:
    # given
    source = package / "marker_aliases.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "marker = Depends(resource)\n"
        "alias = marker\n"
        "@action(dependencies=[alias])\n"
        "async def configured(): return items()\n"
        "@action\n"
        "async def argument(value=marker): return items()\n"
        "@action\n"
        "class ItemsService:\n"
        "    dependency = alias\n"
        "    @action\n"
        "    async def stream(self): return items()\n"
        "async def consume():\n"
        "    await configured()\n"
        "    await argument()\n"
        "    await ItemsService().stream()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [
        ("unmanaged-yield-stream", 17),
        ("unmanaged-yield-stream", 18),
        ("unmanaged-yield-stream", 19),
    ]


def test_annotated_yield_dependencies_on_direct_calls(package: Path) -> None:
    # given
    source = package / "annotated_stream.py"
    source.write_text(
        "from typing import Annotated\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource():\n    yield 1\n"
        "def ordinary():\n    return 1\n"
        "async def items():\n    yield 1\n"
        "@action\n"
        "async def stream(value: Annotated[int, Depends(resource)], /):\n"
        "    return items()\n"
        "@action\n"
        "async def named(*, value: Annotated[int, Depends(resource)] = 1):\n"
        "    return items()\n"
        "@action\n"
        "async def override(value: Annotated[int, Depends(resource)] = Depends(ordinary)):\n"
        "    return items()\n"
        "@action\n"
        "async def nested(value: Annotated[Annotated[int, Depends(resource)], 'info']):\n"
        "    return items()\n"
        "@action\n"
        "async def alternate(value: Annotated[int, Depends(resource), Depends(ordinary)]):\n"
        "    return items()\n"
        "@action\n"
        "async def last(value: Annotated[int, Depends(ordinary), Depends(resource), 'info']):\n"
        "    return items()\n"
        "async def consume(args, kwargs):\n"
        "    await stream()\n"
        "    await named()\n"
        "    await nested()\n"
        "    await alternate()\n"
        "    await last()\n"
        "    await stream(1)\n"
        "    await named(value=1)\n"
        "    await override()\n"
        "    await stream(*args)\n"
        "    await named(**kwargs)\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [
        ("unmanaged-yield-stream", 29),
        ("unmanaged-yield-stream", 30),
        ("unmanaged-yield-stream", 31),
        ("unmanaged-yield-stream", 33),
    ]


def test_annotated_yield_dependencies_on_service_methods(package: Path) -> None:
    # given
    source = package / "annotated_service.py"
    source.write_text(
        "from typing import Annotated\n"
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "@rest\n"
        "class ItemsService:\n"
        "    @rest.query\n"
        "    async def stream(self, value: Annotated[int, Depends(resource)]): return items()\n"
        "    @rest.query\n"
        "    async def managed(self, value: Annotated[int, Depends(resource)]): yield value\n"
        "async def consume():\n"
        "    service = ItemsService()\n"
        "    await service.stream()\n"
        "    await service.stream(1)\n"
        "    await ItemsService.stream(service)\n"
        "    service.managed()\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    # then
    assert messages == [
        ("unmanaged-yield-stream", 14),
        ("unmanaged-yield-stream", 16),
    ]
