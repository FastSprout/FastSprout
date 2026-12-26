"""Hypothesis generation and shrinking, separate from BDD step declarations."""

from collections.abc import Sized
from typing import get_args, get_origin

import hypothesis.strategies as strategies
from hypothesis import Phase as Phase
from hypothesis import find as find
from hypothesis import given as given
from hypothesis import settings as settings
from hypothesis.errors import HypothesisException as HypothesisException
from hypothesis.errors import NoSuchExample as NoSuchExample

__all__ = [
    "HypothesisException",
    "NoSuchExample",
    "Phase",
    "find",
    "given",
    "settings",
    "sized_sample",
    "strategies",
]


def sized_sample(
    annotation: object,
    fallback: strategies.SearchStrategy[object],
    size: int,
    config: settings,
) -> object:
    arguments = get_args(annotation)
    if len(arguments) == 2 and type(None) in arguments:
        annotation = next(item for item in arguments if item is not type(None))
    if annotation is str:
        return "a" * size
    if annotation is bytes:
        return b"a" * size
    if get_origin(annotation) is list:
        items = strategies.from_type(get_args(annotation)[0])
        values = strategies.lists(items, min_size=size, max_size=size)
        return find(values, lambda _: True, settings=config)
    return find(
        fallback,
        lambda value: isinstance(value, Sized) and len(value) == size,
        settings=config,
    )
