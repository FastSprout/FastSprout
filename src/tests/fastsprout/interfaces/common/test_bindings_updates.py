"""Preserve interface declarations when wrapped actions change."""

from functools import wraps

from fastsprout.actions import action
from fastsprout.interfaces.common import Binding, bindings, declare


def test_source_and_wrapper_keep_later_declarations() -> None:
    # given
    repeated = Binding()

    def original() -> None:
        pass

    declare(declare(original, repeated), repeated)

    @wraps(original)
    def wrapped() -> None:
        original()

    # when
    later = Binding()
    declare(original, later)

    # then
    assert list(bindings(original, wrapped)) == [later, repeated, repeated]
    assert list(bindings(wrapped)) == [later, repeated, repeated]

    # when
    declare(wrapped, repeated)
    declare(original, repeated)

    # then
    assert list(bindings(wrapped)) == [
        repeated,
        repeated,
        later,
        repeated,
        repeated,
    ]

    # A wrapper and source can independently add the same binding object.
    @wraps(original)
    def other() -> None:
        original()

    declare(other, repeated)
    declare(original, repeated)
    assert list(bindings(other)) == [
        repeated,
        repeated,
        repeated,
        later,
        repeated,
        repeated,
    ]


def test_linking_an_already_declared_wrapper_keeps_its_binding() -> None:
    # given
    binding = Binding()

    def original() -> None:
        pass

    def wrapper() -> None:
        original()

    declare(original, binding)
    declare(wrapper, binding)

    # when
    vars(wrapper)["__wrapped__"] = original

    # then
    assert list(bindings(wrapper)) == [binding, binding]


def test_bound_action_counts_copied_declarations_once() -> None:
    # given
    async def find() -> int:
        return 1

    query = Binding()
    method = Binding()
    declared = action(find)
    declare(declared, query)
    bound = declared.bind_owner(object())
    declare(declared, method)

    # when
    metadata = list(bindings(declared, bound))
    declare(declared, query)
    repeated = list(bindings(declared, bound))

    # then
    assert metadata == [method, query]
    assert repeated == [query, method, query]
