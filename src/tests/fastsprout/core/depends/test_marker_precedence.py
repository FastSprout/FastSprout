"""Dependency markers follow the effective Annotated metadata."""

from typing import Annotated

import pytest

from fastsprout.core import DependencyInjector, Depends


def first() -> str:
    return "first"


def second() -> str:
    return "second"


def test_last_dependency_marker_wins() -> None:
    # given
    injector = DependencyInjector()

    @injector
    def use(value: Annotated[str, Depends(first), Depends(second)]) -> str:
        return value

    # when
    result = use()

    # then
    assert result == "second"


def test_query_marker_overrides_earlier_dependency() -> None:
    # given
    query = pytest.importorskip("fastapi").Query
    injector = DependencyInjector()

    @injector
    def use(value: Annotated[str, Depends(first), query()] = "default") -> str:
        return value

    # when
    result = use()

    # then
    assert result == "default"


def test_unrelated_metadata_keeps_parameter_default() -> None:
    # given
    injector = DependencyInjector()

    @injector
    def use(value: Annotated[str, "description"] = "default") -> str:
        return value

    # when
    result = use()

    # then
    assert result == "default"
