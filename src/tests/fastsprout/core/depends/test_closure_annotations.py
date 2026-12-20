"""Resolve forward references from callable closures."""

from inspect import signature

from fastsprout.core.depends.signature import closure_namespace, signature_hints


def test_local_forward_annotation() -> None:
    # given
    class ItemSchema:
        pass

    def provide() -> "ItemSchema":
        return ItemSchema()

    # when
    hints = signature_hints(provide, provide, signature(provide))

    # then
    assert hints["return"] is ItemSchema


def test_bound_method_forward_annotation() -> None:
    # given
    class ItemSchema:
        pass

    class Factory:
        def provide(self) -> "ItemSchema":
            return ItemSchema()

    provide = Factory().provide

    # when
    hints = signature_hints(provide, provide, signature(provide))

    # then
    assert hints["return"] is ItemSchema


def test_empty_closure_does_not_break_other_annotations() -> None:
    # given
    value = 1

    def provide() -> int:
        return value

    closure = provide.__closure__
    assert closure is not None
    del closure[0].cell_contents

    # when
    hints = signature_hints(provide, provide, signature(provide))

    # then
    assert hints["return"] is int
    assert not closure_namespace(int)
