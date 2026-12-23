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


def test_direct_partial_calls_with_filled_placeholders(package: Path) -> None:
    source = package / "partial_filled_placeholder.py"
    source.write_text(
        "from functools import partial, Placeholder as hole\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "@action\n"
        "async def stream(required, other, value=Depends(resource)): return items()\n"
        "async def consume(unknown):\n"
        "    await partial(stream, hole, 2)(1)\n"
        "    await partial(stream, hole, 2)(1, 3)\n"
        "    await partial(stream, hole, 2)(1, value=3)\n"
        "    await partial(stream, hole, 2)()\n"
        "    await partial(stream, hole, hole, 2)(1, 3)\n"
        "    await partial(partial(stream, hole, 2), 1)()\n"
        "    await partial(partial(stream, hole, 2), hole, 3)(1)\n"
        "    await partial(stream, hole)()\n"
        "    await partial(stream, hole, 2)(1, 2, 3)\n"
        "    await partial(stream, hole, unknown)(1)\n"
    )

    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    assert messages == [
        ("unmanaged-yield-stream", 9),
        ("unmanaged-yield-stream", 14),
    ]


def test_partial_placeholder_on_a_bound_action(package: Path) -> None:
    source = package / "partial_placeholder_method.py"
    source.write_text(
        "from functools import partial, Placeholder as hole\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "from fastsprout.interfaces.rest import rest\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "alias = hole\n"
        "@rest\n"
        "class ItemsService:\n"
        "    @action\n"
        "    async def stream(self, one, two, dep=Depends(resource)): return items()\n"
        "async def consume():\n"
        "    await partial(ItemsService().stream, alias, 2)(1)\n"
        "    await partial(ItemsService().stream, alias, 2)(1, 3)\n"
    )

    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    assert messages == [("unmanaged-yield-stream", 13)]


def test_partial_placeholder_with_decorator_dependencies(package: Path) -> None:
    source = package / "partial_placeholder_decorator.py"
    source.write_text(
        "from functools import partial, Placeholder as hole\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "@action(dependencies=[Depends(resource)])\n"
        "async def stream(one, two): return items()\n"
        "async def consume():\n"
        "    await partial(stream, hole, 2)(1)\n"
        "    await partial(stream, hole, 2)()\n"
        "    await partial(stream, hole, 2)(1, 3)\n"
    )

    messages = lint(source, "--disable=all", "--enable=unmanaged-yield-stream")

    assert messages == [("unmanaged-yield-stream", 9)]


def test_partial_placeholder_with_unknown_or_invalid_arguments(
    package: Path,
) -> None:
    source = package / "partial_placeholder_unknown.py"
    source.write_text(
        "from functools import partial, Placeholder as hole\n"
        "from fastsprout.actions import action\n"
        "from fastsprout.core import Depends\n"
        "def resource(): yield 1\n"
        "async def items(): yield 1\n"
        "@action\n"
        "async def stream(one, two, *args, dep=Depends(resource)): return items()\n"
        "@action\n"
        "async def keyword(one, two, *, required, dep=Depends(resource)): return items()\n"
        "@action\n"
        "async def extra(one, two, dep=Depends(resource), **kwargs): return items()\n"
        "async def consume(args, kwargs):\n"
        "    await partial(stream, hole, 2)(1)\n"
        "    await partial(keyword, hole, 2)(1)\n"
        "    await partial(extra, hole, 2)(1)\n"
        "    await partial(stream, hole, 2)(*args)\n"
        "    await partial(stream, hole, 2)(**kwargs)\n"
        "    await partial(stream, hole, 2, value=hole)(1)\n"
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
