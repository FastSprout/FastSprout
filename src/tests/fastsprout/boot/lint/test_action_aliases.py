"""Unrelated decorators do not become FastSprout actions through aliases."""

import astroid
import astroid.nodes as nodes
import pytest

import fastsprout.boot.lint.modular_actions as modular_actions


@pytest.mark.parametrize(
    ("definitions", "decorator"),
    [
        ("import external\nalias = external.action\n", "external.action"),
        ("import external\nalias = external.action\n", "alias"),
        ("alias = alias\n", "alias"),
        ("first = second\nsecond = first\n", "second"),
    ],
)
def test_unrelated_decorator_is_not_an_action(
    definitions: str, decorator: str
) -> None:
    # given
    module = astroid.parse(definitions + f"@{decorator}\nclass Pricing: pass\n")
    group = module.body[-1]
    assert isinstance(group, nodes.ClassDef)

    # when
    is_action = modular_actions.action_decorated(group)

    # then
    assert not is_action
