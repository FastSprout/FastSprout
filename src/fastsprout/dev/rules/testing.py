"""Check FastSprout's typed BDD declarations."""

import re
import tokenize
from itertools import chain

import astroid.nodes as nodes
from astroid.exceptions import MroError
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .interface_decorators import decorator_path, inferred_bases

__all__ = ["TestingPhasesChecker"]

PHASES = {
    f"fastsprout.testing.core.steps.{phase}"
    for phase in ("given", "when", "then")
}
DATAS_TEST_BASE = "fastsprout.testing.actions.datas.BaseTestDataS"
DATAS_TEST_FIELDS = {
    "service": "data_service",
    "backend": "data_service",
}
FIXTURES = {
    "_pytest.fixtures.fixture",
    "pytest_asyncio.plugin.fixture",
    "fastsprout.testing.core.steps.given",
}
FIXTURE_PATHS = {
    ("pytest", "fixture"),
    ("pytest_asyncio", "fixture"),
    ("fastsprout", "testing", "core", "pytest", "fixture"),
    ("fastsprout", "testing", "core", "given"),
}


def fixture(binding: nodes.NodeNG) -> bool:
    if not isinstance(binding, nodes.FunctionDef) or not binding.decorators:
        return False
    for decorator in binding.decorators.nodes:
        if decorator_path(decorator)[0] in FIXTURE_PATHS:
            return True
        target = (
            decorator.func if isinstance(decorator, nodes.Call) else decorator
        )
        function = safe_infer(target)
        if (
            isinstance(function, nodes.FunctionDef)
            and function.qname() in FIXTURES
        ):
            return True
    return False


def configured(node: nodes.ClassDef, name: str) -> bool:
    return any(
        (
            isinstance(binding, nodes.AssignName)
            and isinstance(binding.parent, nodes.Assign | nodes.AnnAssign)
            and binding.parent.value is not None
        )
        or (isinstance(binding, nodes.NodeNG) and fixture(binding))
        for binding in node.locals.get(name, ())
    )


def datas_test_owners(node: nodes.ClassDef) -> set[nodes.ClassDef]:
    pending = inferred_bases(node)
    owners = {node}
    found = False
    while pending:
        base = pending.pop()
        if base.qname() == DATAS_TEST_BASE:
            found = True
        elif base not in owners:
            owners.add(base)
            pending.update(inferred_bases(base) - owners)
    return owners if found else set()


def collected_test(node: nodes.ClassDef) -> bool:
    return node.name.startswith("Test") and not any(
        isinstance(value := safe_infer(binding), nodes.Const)
        and value.value is False
        for binding in node.locals.get("__test__", ())
        if isinstance(binding, nodes.NodeNG)
    )


def disabled_field_constraint_test(node: nodes.ClassDef, name: str) -> bool:
    try:
        owners = node.mro()
    except MroError:
        return False
    for owner in owners:
        bindings = owner.locals.get(name, ())
        if bindings:
            value = safe_infer(bindings[0])
            if isinstance(value, nodes.FunctionDef):
                return empty_field_constraint_test(value)
            return isinstance(value, nodes.Const) and value.value is None
    return False


def empty_field_constraint_test(node: nodes.FunctionDef) -> bool:
    if node.decorators and any(
        decorator_path(decorator)[0][-2:] == ("mark", "skip")
        for decorator in node.decorators.nodes
    ):
        return True
    if len(node.body) != 1:
        return False
    statement = node.body[0]
    return isinstance(statement, nodes.Pass) or (
        isinstance(statement, nodes.Expr)
        and isinstance(statement.value, nodes.Const)
        and statement.value.value is Ellipsis
    )


class TestingPhasesChecker(BaseChecker):
    name = "fastsprout-testing"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "C9507": (
                "Use one BDD phase decorator per function",
                "conflicting-test-phases",
                "Declare given, when, and then in separate functions.",
            ),
            "C9508": (
                "BDD phase requires a type annotation for %s",
                "untyped-test-phase",
                "Annotate phase parameters and return values; self and cls are implicit.",
            ),
            "C9509": (
                "BDD decorators already identify the phase; remove the section comment",
                "redundant-test-phase-comment",
                "Do not repeat BDD phases with given/when/then comments.",
            ),
            "C9510": (
                "Use separate when and then phases",
                "combined-test-phase-comment",
                "Keep test execution and verification in distinct phases.",
            ),
            "E9544": (
                "DataS test requires %s",
                "missing-datas-test-config",
                "Define the service and backend or override the data service fixture.",
            ),
            "E9545": (
                "Field constraint test %s is disabled",
                "disabled-field-constraint-test",
                "Keep the inherited Field constraint test or implement its checks.",
            ),
        }
        self.phase_comments: set[int] = set()

    def visit_classdef(self, node: nodes.ClassDef) -> None:
        if not collected_test(node):
            return
        owners = datas_test_owners(node)
        if not owners:
            return
        self.check_field_tests(node)
        self.check_datas_config(node, owners)

    def check_field_tests(self, node: nodes.ClassDef) -> None:
        for name in (
            "test_field_lengths",
            "test_field_numbers",
            "test_field_inputs",
        ):
            if disabled_field_constraint_test(node, name):
                self.add_message(
                    "disabled-field-constraint-test", node=node, args=(name,)
                )

    def check_datas_config(
        self, node: nodes.ClassDef, owners: set[nodes.ClassDef]
    ) -> None:
        for field, fixture in DATAS_TEST_FIELDS.items():
            if not any(
                configured(owner, field) or configured(owner, fixture)
                for owner in owners
            ):
                self.add_message(
                    "missing-datas-test-config", node=node, args=(field,)
                )

    def visit_module(self, node: nodes.Module) -> None:
        source = node.stream()
        self.phase_comments.clear()
        if source is None:
            return
        with source:
            comments = [
                token
                for token in tokenize.tokenize(source.readline)
                if token.type == tokenize.COMMENT
            ]
            for token in comments:
                if re.fullmatch(r"#\s*when\s*/\s*then\s*", token.string):
                    self.add_message(
                        "combined-test-phase-comment",
                        node=node,
                        line=token.start[0],
                    )
            self.phase_comments = {
                token.start[0]
                for token in comments
                if re.fullmatch(r"#\s*(given|when|then)\s*", token.string)
            }

    def is_phase(self, decorator: nodes.NodeNG) -> bool:
        target = (
            decorator.func if isinstance(decorator, nodes.Call) else decorator
        )
        function = safe_infer(target)
        return (
            isinstance(function, nodes.FunctionDef)
            and function.qname() in PHASES
        )

    def visit_functiondef(self, node: nodes.FunctionDef) -> None:
        if node.decorators is None:
            return
        phases = sum(
            self.is_phase(decorator) for decorator in node.decorators.nodes
        )
        if not phases:
            return
        if phases > 1:
            self.add_message("conflicting-test-phases", node=node)
        self.check_annotations(node)
        self.check_comments(node)

    visit_asyncfunctiondef = visit_functiondef

    def check_comments(self, node: nodes.FunctionDef) -> None:
        for line in sorted(self.phase_comments):
            if node.fromlineno <= line <= node.tolineno:
                self.add_message(
                    "redundant-test-phase-comment", node=node, line=line
                )

    def check_annotations(self, node: nodes.FunctionDef) -> None:
        args = node.args
        pairs = chain(
            zip(args.posonlyargs, args.posonlyargs_annotations, strict=True),
            zip(args.args or (), args.annotations, strict=True),
            zip(args.kwonlyargs, args.kwonlyargs_annotations, strict=True),
        )
        annotations: list[tuple[str | None, nodes.NodeNG | None]] = [
            (argument.name, annotation) for argument, annotation in pairs
        ]
        annotations.extend(
            (
                ("return", node.returns),
                (args.vararg, args.varargannotation),
                (args.kwarg, args.kwargannotation),
            )
        )
        for name, annotation in annotations:
            if name and name not in {"self", "cls"} and annotation is None:
                self.add_message("untyped-test-phase", node=node, args=(name,))
