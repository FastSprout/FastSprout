"""Check direct partial calls to stream actions."""

from pathlib import Path

from tests.tools.test_pylint import lint


def test_direct_partial_calls_with_yield_dependencies(package: Path) -> None:
    source = package / "partial_stream.py"
    source.write_text(
        "from functools import partial as bind\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "@action\n"
        "async def stream(value=Depends(resource)): return items()\n"
        "async def consume(args, kwargs):\n"
        "    await bind(stream)()\n"
        "    await bind(bind(stream))()\n"
        "    await bind(stream, 1)()\n"
        "    await bind(stream, value=1)()\n"
        "    await bind(stream)(value=1)\n"
        "    await bind(stream, *args)()\n"
        "    await bind(stream)(**kwargs)\n"
        "    saved = bind(stream)\n"
        "    saved.keywords['value'] = 1\n"
        "    await saved()\n"
        "    await bind(bind(stream, value=1))()\n"
    )

    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    assert messages == [
        ("unmanaged-yield-stream", 9),
        ("unmanaged-yield-stream", 10),
    ]


def test_partial_placeholder_is_not_treated_as_a_bound_argument(
    package: Path,
) -> None:
    source = package / "partial_placeholder.py"
    source.write_text(
        "from functools import partial, Placeholder as hole\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "@action\n"
        "async def stream(required, value=Depends(resource)): return items()\n"
        "alias = hole\n"
        "async def consume():\n"
        "    await partial(stream, hole)()\n"
        "    await partial(stream, value=hole)()\n"
        "    await partial(partial(stream, alias))()\n"
    )

    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    assert not messages


def test_direct_partial_of_a_bound_service_action(package: Path) -> None:
    source = package / "partial_service.py"
    source.write_text(
        "from functools import partial\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "@rest\n"
        "class ItemsService:\n"
        "    @action\n"
        "    async def stream(self, value=Depends(resource)): return items()\n"
        "async def consume():\n"
        "    await partial(ItemsService().stream)()\n"
        "    await partial(ItemsService().stream, value=1)()\n"
    )

    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    assert messages == [("unmanaged-yield-stream", 12)]


def test_direct_partial_of_service_with_yield_dependencies(
    package: Path,
) -> None:
    source = package / "partial_service_fields.py"
    source.write_text(
        "from functools import partial\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "@rest\n"
        "class ItemsService:\n"
        "    dependency = Depends(resource)\n"
        "    @action\n"
        "    async def stream(self): return items()\n"
        "    @action(dependencies=[Depends(resource)])\n"
        "    async def configured(self): return items()\n"
        "async def consume():\n"
        "    await partial(ItemsService().stream)()\n"
        "    await partial(ItemsService().configured)()\n"
    )

    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    assert messages == [
        ("unmanaged-yield-stream", 15),
        ("unmanaged-yield-stream", 16),
    ]


def test_direct_partial_on_final_service_receiver(package: Path) -> None:
    source = package / "partial_final_service.py"
    source.write_text(
        "from functools import partial\n"
        "from typing import final\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "@final\n"
        "@rest\n"
        "class ItemsService:\n"
        "    dependency = Depends(resource)\n"
        "    @action\n"
        "    async def stream(self): return items()\n"
        "    @action\n"
        "    async def consume(self):\n"
        "        await partial(self.stream)()\n"
    )

    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    assert messages == [("unmanaged-yield-stream", 16)]
