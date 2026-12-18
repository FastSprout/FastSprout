from collections.abc import Awaitable, Callable, Iterable
from inspect import getfile
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from fastsprout.actions import action
from fastsprout.boot import Boot
from fastsprout.core import DependencyInjector
from fastsprout.core.exceptions import FastSproutError
from fastsprout.interfaces.common import BoundAction, ModuleSelection
from fastsprout.interfaces.rest import Rest, rest
from fastsprout.modular import Facade, Module


@rest.get("/health")
async def catalog_health() -> bool:
    return True


@rest.get("/health")
async def other_health() -> bool:
    return False


@action
async def internal_status() -> bool:
    return True


@rest.get("/health")
async def order_count() -> int:
    return 3


class CatalogVersion(Facade):
    health: Callable[[], Awaitable[bool]] = catalog_health


class OtherVersion(Facade):
    health: Callable[[], Awaitable[bool]] = other_health
    internal_status: Callable[[], Awaitable[bool]] = internal_status


class OrdersVersion(Facade):
    orders: Callable[[], Awaitable[int]] = order_count


catalog_module = Module(CatalogVersion)
other_module = Module(OtherVersion)
orders_module = Module(OrdersVersion)


class TestRestVersioning:
    @pytest.mark.asyncio
    async def test_non_rest_actions_do_not_require_a_version(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        (tmp_path / "pyproject.toml").write_text("[project", encoding="utf-8")
        monkeypatch.setattr(
            "fastsprout.modular.implementation.exposure.getfile",
            lambda _: str(tmp_path / "facade.py"),
        )

        class Capture(ModuleSelection):
            names: tuple[str, ...] = ()

            async def run_actions(
                self, actions: Iterable[BoundAction], /
            ) -> None:
                self.names = tuple(bound.name for bound in actions)

        class Local(Facade):
            internal_status: Callable[[], Awaitable[bool]] = internal_status

        capture = Capture()
        capture.include(Module(OtherVersion))
        api = Rest()
        api.include(Module(Local))
        app = api.asgi(Boot(api))

        # when
        await Boot(capture).run()
        async with app.router.lifespan_context(app):
            routes = tuple(app.routes)

        # then
        assert capture.names == ("health", "internal_status")
        assert not routes

    @pytest.mark.asyncio
    async def test_source_version_belongs_to_the_declared_facade(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        class CustomCatalog(CatalogVersion):
            health: Callable[[], Awaitable[bool]] = other_health

        (tmp_path / "pyproject.toml").write_text(
            '[project]\nversion = "8.0.0"\n', encoding="utf-8"
        )
        monkeypatch.setattr(
            "fastsprout.modular.implementation.exposure.getfile",
            lambda facade: (
                str(tmp_path / "facade.py")
                if facade is CustomCatalog
                else getfile(facade)
            ),
        )

        def configure(injector: DependencyInjector) -> None:
            injector.dependency_providers[CatalogVersion] = CustomCatalog

        async def serve(app: FastAPI) -> None:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                # when
                declared = await client.get("/api/catalog-version/v0/health")
                custom = await client.get("/api/catalog-version/v8/health")

            # then
            assert declared.status_code == 200 and declared.json() is False
            assert custom.status_code == 404

        api = Rest(serve=serve)
        module = Module(CatalogVersion, configure=configure)
        api.include(module)

        # when
        await Boot(api).run()

        # then
        assert api.modules[0] is module

    @pytest.mark.asyncio
    async def test_installed_module_majors_have_independent_routes_and_docs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # given
        monkeypatch.syspath_prepend(str(tmp_path))
        for name, version, facade in (
            ("catalog", "1.7.3", CatalogVersion),
            ("orders", "1.8.0", OrdersVersion),
            ("other", "2.0.0rc1", OtherVersion),
        ):
            info = tmp_path / f"{name}-{version}.dist-info"
            info.mkdir()
            (info / "METADATA").write_text(
                f"Name: {name}\nVersion: {version}\n", encoding="utf-8"
            )
            (info / "entry_points.txt").write_text(
                f"[fastsprout.modules]\n{name} = {__name__}:{facade.__name__}\n",
                encoding="utf-8",
            )

        async def serve(app: FastAPI) -> None:
            async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                # when
                first = await client.get("/api/catalog/v1/health")
                second = await client.get("/api/other/v2/health")
                orders_health = await client.get("/api/orders/v1/health")
                old_url = await client.get("/health")
                docs = await client.get("/api/other/v2/docs")
                redoc = await client.get("/api/other/v2/redoc")
                v1 = (await client.get("/api/catalog/v1/openapi.json")).json()
                v2 = (await client.get("/api/other/v2/openapi.json")).json()
                orders = (
                    await client.get("/api/orders/v1/openapi.json")
                ).json()

            # then
            assert first.json() is True and second.json() is False
            assert orders_health.json() == 3
            assert old_url.status_code == 404
            assert docs.status_code == redoc.status_code == 200
            assert "/api/other/v2/openapi.json" in docs.text
            assert "/api/other/v2/openapi.json" in redoc.text
            assert {"url": "/api/catalog/v1"} in v1["servers"]
            assert {"url": "/api/other/v2"} in v2["servers"]
            assert v2["info"]["version"] == "2"
            assert set(v1["paths"]) == {"/health"}
            assert set(orders["paths"]) == {"/health"}
            assert set(v2["paths"]) == {"/health"}

        api = Rest(serve=serve)
        api.include(
            Module(CatalogVersion),
            Module(OrdersVersion),
            Module(OtherVersion),
        )
        await Boot(api).run()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "project",
        [
            None,
            "",
            "[project]\n",
            '[project]\nversion = "bad"',
            "[project]\nversion = 2",
            "[project",
        ],
    )
    async def test_invalid_source_version_blocks_rest_startup(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        project: str | None,
    ) -> None:
        # given
        module = tmp_path / "local"
        module.mkdir()
        if project:
            (tmp_path / "pyproject.toml").write_text(
                '[project]\nversion = "8.0.0"\n', encoding="utf-8"
            )
            (module / "pyproject.toml").write_text(project, encoding="utf-8")

        def source_file(_: object) -> str:
            if project is None:
                raise TypeError
            return str(module / "facade.py")

        monkeypatch.setattr(
            "fastsprout.modular.implementation.exposure.getfile",
            source_file,
        )
        served = False

        async def serve(app: FastAPI) -> None:
            nonlocal served
            served = True

        api = Rest(serve=serve)
        api.include(Module(OtherVersion))

        # when
        with pytest.RaisesGroup(
            pytest.RaisesExc(
                FastSproutError,
                match="(Invalid|Missing) module (version|metadata)",
            )
        ):
            await Boot(api).run()

        # then
        assert not served
