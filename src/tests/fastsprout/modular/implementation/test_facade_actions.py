"""A facade exposes actions without implementing them."""

from collections.abc import Awaitable, Callable
from pathlib import Path
from runpy import run_path

import pytest

from fastsprout.actions import action
from fastsprout.core import FastSproutError
from fastsprout.modular import Facade, Module


def invalid_facade(name: str) -> type[Facade]:
    cases = Path(__file__).with_name("facade_action_cases.py.txt")
    facade = run_path(str(cases))[name]
    assert isinstance(facade, type) and issubclass(facade, Facade)
    return facade


class TestFacadeActions:
    @pytest.mark.asyncio
    @pytest.mark.parametrize("inherited", [False, True])
    async def test_method_action_is_rejected(self, inherited: bool) -> None:
        # given
        facade = invalid_facade("Derived" if inherited else "Catalog")

        # when
        with pytest.raises(FastSproutError) as error:
            async with Module(facade):
                pass

        # then
        assert "Catalog.price" in str(error.value)

    @pytest.mark.asyncio
    async def test_separate_action_field_is_allowed(self) -> None:
        # given
        @action
        async def calculate_price() -> int:
            return 12

        class Catalog(Facade):
            price: Callable[[], Awaitable[int]] = calculate_price

        # when
        async with Module(Catalog) as catalog:
            result = await catalog.price()

        # then
        assert result == 12

    @pytest.mark.asyncio
    async def test_private_method_action_is_rejected(self) -> None:
        # given
        facade = invalid_facade("PrivateCatalog")

        # when
        with pytest.raises(FastSproutError) as error:
            async with Module(facade):
                pass

        # then
        assert "PrivateCatalog._price" in str(error.value)

    @pytest.mark.asyncio
    async def test_wrapped_method_action_is_rejected(self) -> None:
        # given
        facade = invalid_facade("WrappedCatalog")

        # when
        with pytest.raises(FastSproutError) as error:
            async with Module(facade):
                pass

        # then
        assert "WrappedCatalog.price" in str(error.value)

    @pytest.mark.asyncio
    async def test_interface_method_is_rejected(self) -> None:
        # given
        facade = invalid_facade("InterfaceCatalog")

        # when
        with pytest.raises(FastSproutError) as error:
            async with Module(facade):
                pass

        # then
        assert "InterfaceCatalog.price" in str(error.value)

    @pytest.mark.asyncio
    async def test_structural_facade_method_is_rejected(self) -> None:
        # given
        class Catalog:
            @classmethod
            def __help__(cls) -> str:
                return "Catalog"

            @action
            async def price(self) -> int:
                return 12

        # when
        with pytest.raises(FastSproutError) as error:
            async with Module(Catalog):
                pass

        # then
        assert "Catalog.price" in str(error.value)

    @pytest.mark.asyncio
    async def test_static_and_class_actions_are_rejected(self) -> None:
        # given
        static = invalid_facade("StaticCatalog")
        reverse_static = invalid_facade("ReverseStaticCatalog")
        class_method = invalid_facade("ClassCatalog")
        static_stream = invalid_facade("StaticStreamCatalog")

        # when
        for facade in (static, reverse_static, class_method, static_stream):
            with pytest.raises(FastSproutError) as error:
                async with Module(facade):
                    pass

            # then
            assert "Catalog.price" in str(error.value)

    @pytest.mark.asyncio
    async def test_overridden_action_is_not_exposed(self) -> None:
        # given
        catalog_type = invalid_facade("Derived")

        field = "price"
        setattr(catalog_type, field, None)

        # when
        async with Module(catalog_type) as catalog:
            result = catalog.price

        # then
        assert result is None
