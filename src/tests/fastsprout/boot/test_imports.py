"""Check Boot's public module attributes."""

import pytest

import fastsprout.boot as boot
from fastsprout.core.exceptions import FastSproutError


def test_missing_attribute_raises_framework_attribute_error() -> None:
    name = "missing"
    with pytest.raises(AttributeError, match="missing") as error:
        getattr(boot, name)

    assert isinstance(error.value, FastSproutError)
