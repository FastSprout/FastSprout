"""Recognize valid DataS schema types without guessing unknown bases."""

import astroid.nodes as nodes
from astroid.bases import Instance
from astroid.objects import FrozenSet
from astroid.util import safe_infer

from .consts import SCHEMA_BASE

__all__ = ["class_or_unknown", "invalid_filter_schema", "invalid_schema"]

SCHEMA_CLASSES = {
    "fastsprout.core.types.schema.Schema",
    "fastsprout.core.fields.visibility.EntityVisibility",
}
UNDEFINED_CLASS = "fastsprout.core.types.undefined.UndefinedType"


def inferred_bases(target: nodes.ClassDef) -> list[nodes.ClassDef] | None:
    bases: list[nodes.ClassDef] = []
    for base in target.bases:
        candidate = safe_infer(
            base.value if isinstance(base, nodes.Subscript) else base
        )
        if not isinstance(candidate, nodes.ClassDef):
            return None
        bases.append(candidate)
    return bases


def class_or_unknown(target: nodes.ClassDef, allowed: set[str]) -> bool:
    pending = [target]
    seen: set[nodes.ClassDef] = set()
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        if current.qname() in allowed:
            return True
        seen.add(current)
        bases = inferred_bases(current)
        if bases is None:
            return True
        pending.extend(bases)
    return False


def invalid_filter_schema(value: nodes.NodeNG, *, allow_none: bool) -> bool:
    return invalid_schema(value, allow_none=allow_none, filter_only=True)


def invalid_schema(
    value: nodes.NodeNG, *, allow_none: bool, filter_only: bool = False
) -> bool:
    inferred = safe_infer(value)
    if isinstance(inferred, nodes.Const):
        return inferred.value is not None or not allow_none
    if isinstance(inferred, nodes.ClassDef):
        return not class_or_unknown(
            inferred, {SCHEMA_BASE} if filter_only else SCHEMA_CLASSES
        )
    if isinstance(inferred, Instance):
        return filter_only or inferred.qname() != UNDEFINED_CLASS
    return isinstance(
        inferred,
        nodes.FunctionDef
        | nodes.Lambda
        | nodes.List
        | nodes.Tuple
        | nodes.Dict
        | nodes.Set
        | FrozenSet,
    )
