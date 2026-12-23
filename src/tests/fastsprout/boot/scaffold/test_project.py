"""Layer closure and public module dependency declarations."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from fastsprout.boot.scaffold import Layer, ModuleDependency, generate_module
from fastsprout.boot.scaffold.project import resolve_layers
from fastsprout.core import FastSproutError


class TestLayers:
    @pytest.mark.parametrize(
        ("requested", "expected"),
        [
            ((), {Layer.CORE, Layer.MODULAR}),
            (
                (Layer.DATA_SQL,),
                {
                    Layer.CORE,
                    Layer.MODULAR,
                    Layer.ACTIONS,
                    Layer.DATA,
                    Layer.DATA_SQL,
                },
            ),
            (
                (Layer.EVENTS_NATS,),
                {
                    Layer.CORE,
                    Layer.MODULAR,
                    Layer.ACTIONS,
                    Layer.EVENTS,
                    Layer.EVENTS_NATS,
                },
            ),
        ],
    )
    def test_dependencies(
        self, requested: tuple[Layer, ...], expected: set[Layer]
    ) -> None:
        # given
        layers = requested

        # when
        selected = resolve_layers(layers)

        # then
        assert set(selected) == expected
        assert len(selected) == len(expected)

    def test_core_only(self, tmp_path: Path) -> None:
        # given
        destination = tmp_path / "module"

        # when
        generate_module(
            "example",
            destination,
            layers=(),
            modules=(
                ModuleDependency(
                    facade="orders.facade:OrdersFacade",
                    requirement="acme-orders>=1,<2",
                ),
            ),
            lock=False,
        )

        # then
        assert not (destination / "src/example/actions").exists()
        assert not (destination / "src/example/data").exists()
        assert not (destination / "src/example/events").exists()
        assert (
            "    actions\n" not in (destination / ".importlinter").read_text()
        )
        checked = subprocess.run(
            [
                sys.executable,
                "-c",
                "import asyncio\n"
                "from decimal import Decimal\n"
                "from example.facade import ExampleFacade, ExampleSettings, calculate_total\n"
                "from example.module import module\n"
                "assert module.settings is ExampleSettings\n"
                "settings = ExampleSettings(unit_price=Decimal('5.75'), max_quantity=4)\n"
                "assert calculate_total(3, settings.unit_price, settings.max_quantity) == Decimal('17.25')\n"
                "async def activate():\n"
                "    async with module as facade:\n"
                "        assert isinstance(facade, ExampleFacade)\n"
                "asyncio.run(activate())\n",
            ],
            cwd=destination,
            env={**os.environ, "PYTHONPATH": str(destination / "src")},
            capture_output=True,
            text=True,
            check=False,
        )
        assert checked.returncode == 0, checked.stderr

    def test_module_with_actions_uses_public_facade(
        self, tmp_path: Path
    ) -> None:
        # given
        destination = tmp_path / "module"
        generate_module(
            "example",
            destination,
            layers=(Layer.ACTIONS,),
            modules=(
                ModuleDependency(
                    facade="orders.facade:OrdersFacade",
                    requirement="acme-orders>=1,<2",
                ),
            ),
            lock=False,
            git=False,
        )

        # when
        checked = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "--no-cov",
                "src/tests",
            ],
            cwd=destination,
            env={**os.environ, "PYTHONPATH": str(destination / "src")},
            capture_output=True,
            text=True,
            check=False,
        )

        # then
        assert checked.returncode == 0, checked.stdout + checked.stderr


class TestModuleDependency:
    def test_requirement(self) -> None:
        # given
        value = "orders.facade:OrdersFacade=acme_orders>=1,<2"

        # when
        module = ModuleDependency.parse(value)

        # then
        assert module.package == "orders"
        assert module.field == "orders"
        assert module.symbol == "OrdersFacade"
        assert module.distribution == "acme-orders"
        assert module.requirement == "acme_orders>=1,<2"

    @pytest.mark.parametrize(
        "value",
        [
            "orders.facade:OrdersFacade",
            "orders.internal:OrdersFacade=orders",
            "orders.facade:_Private=orders",
            "class.facade:OrdersFacade=orders",
            "orders.facade:OrdersFacade=orders; python_version<'3.13'",
            "orders.facade:OrdersFacade=not valid",
        ],
    )
    def test_invalid(self, value: str) -> None:
        # given
        declaration = value

        # when
        with pytest.raises(FastSproutError):
            ModuleDependency.parse(declaration)

    def test_invalid_source(self, tmp_path: Path) -> None:
        # given
        source = tmp_path

        # when
        with pytest.raises(FastSproutError, match=r"pyproject\.toml"):
            ModuleDependency(
                facade="orders.facade:OrdersFacade",
                requirement="orders",
                source=source,
            )

    @pytest.mark.parametrize(
        ("name", "version", "error"),
        [
            ("another", "1.0.0", "expected"),
            ("orders", "0.1.0", "does not satisfy"),
        ],
    )
    def test_source_identity(
        self, tmp_path: Path, name: str, version: str, error: str
    ) -> None:
        # given
        (tmp_path / "pyproject.toml").write_text(
            f'[project]\nname="{name}"\nversion="{version}"\n'
        )

        # when
        with pytest.raises(FastSproutError, match=error):
            ModuleDependency(
                facade="orders.facade:OrdersFacade",
                requirement="orders>=1,<2",
                source=tmp_path,
            )

    @pytest.mark.parametrize(
        "target",
        ["example.facade:ExampleFacade", "settings.facade:SettingsFacade"],
    )
    def test_self_and_reserved(self, tmp_path: Path, target: str) -> None:
        # given
        module = ModuleDependency(facade=target, requirement="other")
        destination = tmp_path / "module"

        # when
        with pytest.raises(FastSproutError, match="self module"):
            generate_module(
                "example", destination, modules=(module,), lock=False
            )

        # then
        assert not destination.exists()


class TestPublicBoundary:
    @pytest.mark.parametrize(
        "private", ["", "contracts.pricing", "facade.internal"]
    )
    @pytest.mark.parametrize("typing_only", [False, True])
    def test_provider_boundary(
        self, tmp_path: Path, private: str, typing_only: bool
    ) -> None:
        # given
        provider = generate_module("orders", tmp_path / "orders", lock=False)
        (provider / "src/orders/facade/internal.py").write_text(
            'from ..contracts import PriceRequest\n__all__ = ["PriceRequest"]\n'
        )
        consumer = generate_module(
            "billing",
            tmp_path / "billing",
            lock=False,
            modules=(
                ModuleDependency(
                    facade="orders.facade:OrdersFacade",
                    requirement="acme-orders>=1,<2",
                ),
            ),
        )
        target = consumer / "src/billing/domain/__init__.py"
        if private:
            statement = f"from orders.{private} import PriceRequest\n"
            target.write_text(
                "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    "
                + statement
                if typing_only
                else statement
            )

        # when
        checked = subprocess.run(
            [
                str(Path(sys.executable).with_name("lint-imports")),
                "--no-cache",
                "--no-logo",
            ],
            cwd=consumer,
            env={
                **os.environ,
                "PYTHONPATH": os.pathsep.join(
                    (str(consumer / "src"), str(provider / "src"))
                ),
            },
            capture_output=True,
            text=True,
            check=False,
        )

        # then
        assert checked.returncode == bool(private), (
            checked.stdout + checked.stderr
        )
        assert ("BROKEN" in checked.stdout) == bool(private)
