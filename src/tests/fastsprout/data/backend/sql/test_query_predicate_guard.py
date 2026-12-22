"""Python predicates cannot be compiled into SQL directly."""

import pytest

from fastsprout.core import FastSproutError
from fastsprout.data.backend.sql import SQLQuery

from .conftest import HeroEntity


def test_python_predicate_requires_stream() -> None:
    # given
    query = SQLQuery(HeroEntity).where(lambda hero: hero.age > 5)

    # when
    with pytest.raises(
        TypeError, match="require query execution through stream"
    ) as failure:
        query.build()

    # then
    assert isinstance(failure.value, FastSproutError)
