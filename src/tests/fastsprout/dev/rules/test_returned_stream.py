"""Check direct coroutine actions that cannot keep dependencies alive."""

from pathlib import Path

import pytest

from tests.tools.test_pylint import lint


def test_direct_returned_stream_with_yield_dependency(package: Path) -> None:
    source = package / "stream.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "def resource():\n"
        "    yield 1\n"
        "async def async_resource():\n"
        "    yield 1\n"
        "async def items():\n"
        "    yield 1\n"
        "@action\n"
        "async def action_stream(value=Depends(resource)):\n"
        "    return items()\n"
        "@rest.query\n"
        "async def endpoint(*, value=Depends(async_resource)):\n"
        "    return items()\n"
        "async def consume(args, kwargs):\n"
        "    await action_stream()\n"
        "    await endpoint()\n"
        "    await action_stream(1)\n"
        "    await endpoint(value=1)\n"
        "    await action_stream(*args)\n"
        "    await endpoint(**kwargs)\n"
    )
    assert lint(source, "--disable=all", "--enable=unmanaged-yield-stream") == [
        ("unmanaged-yield-stream", 17),
        ("unmanaged-yield-stream", 18),
    ]


def test_streams_returned_from_multiple_branches(package: Path) -> None:
    source = package / "branches.py"
    source.write_text(
        "from fastsprout.actions import action\nfrom fastsprout.core import Depends\n"
        "def resource():\n    yield 1\n"
        "async def items():\n    yield 1\n"
        "@action\n"
        "async def stream(flag, value=Depends(resource)):\n"
        "    if flag:\n        return items()\n"
        "    return items()\n"
        "@action\n"
        "async def unknown(flag, value=Depends(resource)):\n"
        "    if flag:\n        return items()\n"
        "    return flag\n"
        "async def consume():\n"
        "    await stream(True)\n"
        "    await unknown(True)\n"
    )
    assert lint(source, "--disable=all", "--enable=unmanaged-yield-stream") == [
        ("unmanaged-yield-stream", 18)
    ]


def test_managed_generators_and_unknown_calls_are_not_reported(
    package: Path,
) -> None:
    source = package / "valid_stream.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "def resource():\n"
        "    yield 1\n"
        "async def items():\n"
        "    yield 1\n"
        "@rest.query\n"
        "async def endpoint(value=Depends(resource)):\n"
        "    yield value\n"
        "@action\n"
        "async def safe(value=Depends(resource)):\n"
        "    return value\n"
        "@action\n"
        "async def dynamic(value=Depends(resource)):\n"
        "    return unknown()\n"
        "@action\n"
        "async def ordinary(value=1):\n"
        "    return items()\n"
        "@action\n"
        "async def custom(value=object()):\n"
        "    return items()\n"
        "@action\n"
        "async def inferred(value=Depends()):\n"
        "    return items()\n"
        "async def consume(args, kwargs):\n"
        "    endpoint()\n"
        "    await safe()\n"
        "    await dynamic()\n"
        "    await dynamic(*args, **kwargs)\n"
        "    await ordinary()\n"
        "    await custom()\n"
        "    await inferred()\n"
    )
    assert not lint(source, "--disable=all", "--enable=unmanaged-yield-stream")


def test_method_calls_respect_bound_receiver_and_explicit_values(
    package: Path,
) -> None:
    source = package / "method_stream.py"
    source.write_text(
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "def resource():\n"
        "    yield 1\n"
        "async def items():\n"
        "    yield 1\n"
        "@rest\n"
        "class ItemsService:\n"
        "    @rest.query\n"
        "    async def stream(self, value=Depends(resource)):\n"
        "        return items()\n"
        "async def consume():\n"
        "    items_service = ItemsService()\n"
        "    await items_service.stream()\n"
        "    await items_service.stream(1)\n"
        "    await items_service.stream(value=1)\n"
        "    await ItemsService.stream(items_service, 1)\n"
    )
    assert lint(source, "--disable=all", "--enable=unmanaged-yield-stream") == [
        ("unmanaged-yield-stream", 14)
    ]


def test_fresh_service_with_yield_field_is_reported(package: Path) -> None:
    source = package / "field_stream.py"
    source.write_text(
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "def resource():\n"
        "    yield 1\n"
        "async def items():\n"
        "    yield 1\n"
        "@rest\n"
        "class ItemsService:\n"
        "    resource = Depends(resource)\n"
        "    @rest.query\n"
        "    async def stream(self):\n"
        "        return items()\n"
        "class SafeService(ItemsService):\n"
        "    resource = None\n"
        "class CustomizedService(ItemsService):\n"
        "    def __init__(self): pass\n"
        "async def consume(service):\n"
        "    await ItemsService().stream()\n"
        "    await SafeService().stream()\n"
        "    await CustomizedService().stream()\n"
        "    await service.stream()\n"
        "    fresh = ItemsService()\n"
        "    await fresh.stream()\n"
        "    saved = fresh.stream\n"
        "    await saved()\n"
        "async def use_default(service=ItemsService()):\n"
        "    await service.stream()\n"
        "def make_service(): return ItemsService()\n"
        "async def use_factory():\n"
        "    service = make_service()\n"
        "    await service.stream()\n"
        "async def use_ambiguous(flag):\n"
        "    service = ItemsService()\n"
        "    if flag: service = ItemsService()\n"
        "    await service.stream()\n"
        "async def use_ambiguous_saved(flag, other):\n"
        "    service = ItemsService()\n"
        "    saved = service.stream\n"
        "    if flag: saved = other\n"
        "    await saved()\n"
    )
    assert lint(source, "--disable=all", "--enable=unmanaged-yield-stream") == [
        ("unmanaged-yield-stream", 18),
        ("unmanaged-yield-stream", 23),
        ("unmanaged-yield-stream", 25),
    ]


def test_stream_returned_from_another_service_method(package: Path) -> None:
    source = package / "method_source.py"
    source.write_text(
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "def resource():\n"
        "    yield 1\n"
        "@rest\n"
        "class ItemsService:\n"
        "    @rest.query\n"
        "    async def items(self):\n"
        "        yield 1\n"
        "    @rest.query\n"
        "    async def stream(self, value=Depends(resource)):\n"
        "        return self.items()\n"
        "async def consume():\n"
        "    await ItemsService().stream()\n"
    )
    assert lint(source, "--disable=all", "--enable=unmanaged-yield-stream") == [
        ("unmanaged-yield-stream", 14)
    ]


@pytest.mark.parametrize(
    ("provider", "expected"),
    [
        ("Resource()", True),
        ("Resource().provide", True),
        ("AsyncResource()", True),
        ("InheritedResource()", True),
        ("PlainResource()", False),
        ("Resource", False),
    ],
)
def test_yielding_callable_providers(
    package: Path, provider: str, expected: bool
) -> None:
    source = package / "callable_provider.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "class Resource:\n"
        "    def __call__(self): yield 1\n"
        "    async def provide(self): yield 1\n"
        "class AsyncResource:\n"
        "    async def __call__(self): yield 1\n"
        "class InheritedResource(Resource): pass\n"
        "class PlainResource:\n"
        "    def __call__(self): return 1\n"
        "async def items(): yield 1\n"
        "@action\n"
        f"async def stream(value=Depends({provider})):\n"
        "    return items()\n"
        "async def consume():\n"
        "    await stream()\n"
    )
    assert lint(source, "--disable=all", "--enable=unmanaged-yield-stream") == (
        [("unmanaged-yield-stream", 16)] if expected else []
    )


def test_decorated_generator_provider_is_not_guessed(package: Path) -> None:
    source = package / "context_manager.py"
    source.write_text(
        "from contextlib import contextmanager\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "@contextmanager\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "@action\n"
        "async def stream(value=Depends(resource)):\n"
        "    return items()\n"
        "async def consume():\n"
        "    await stream()\n"
    )
    assert not lint(source, "--disable=all", "--enable=unmanaged-yield-stream")


def test_static_generator_provider_is_reported(package: Path) -> None:
    source = package / "static_provider.py"
    source.write_text(
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "class Resource:\n"
        "    @staticmethod\n"
        "    def provide(): yield 1\n"
        "async def items(): yield 1\n"
        "@action\n"
        "async def stream(value=Depends(Resource.provide)):\n"
        "    return items()\n"
        "async def consume():\n"
        "    await stream()\n"
    )
    assert lint(source, "--disable=all", "--enable=unmanaged-yield-stream") == [
        ("unmanaged-yield-stream", 11)
    ]


def test_decorated_stream_source_is_not_guessed(package: Path) -> None:
    source = package / "context_manager_source.py"
    source.write_text(
        "from contextlib import asynccontextmanager\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "@asynccontextmanager\n"
        "async def items(): yield 1\n"
        "@action\n"
        "async def stream(value=Depends(resource)):\n"
        "    return items()\n"
        "async def consume():\n"
        "    await stream()\n"
    )
    assert not lint(source, "--disable=all", "--enable=unmanaged-yield-stream")
