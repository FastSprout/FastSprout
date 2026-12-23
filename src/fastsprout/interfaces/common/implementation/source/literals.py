"""Read literal values without executing Python code."""

import ast

__all__ = [
    "empty_iterable",
    "literal_arguments",
    "literal_mapping",
    "literal_truth",
]


def literal_pair(
    key: ast.expr | None, item: ast.expr, *, strict: bool
) -> dict[str, ast.expr] | None:
    match key:
        case None:
            return literal_mapping(item, strict=strict)
        case ast.Constant(value=str() as name):
            return {name: item}
    return None


def literal_mapping(
    value: ast.expr, *, strict: bool = False
) -> dict[str, ast.expr] | None:
    if not isinstance(value, ast.Dict):
        return None
    result: dict[str, ast.expr] = {}
    for key, item in zip(value.keys, value.values, strict=True):
        if (nested := literal_pair(key, item, strict=strict)) is not None:
            result.update(nested)
        elif strict or key is not None:
            return None
        else:
            result = dict.fromkeys(result, ast.Constant(None))
    return result


def literal_arguments(
    values: list[ast.expr], *, known_before_dynamic: int = 1
) -> list[ast.expr] | None:
    result: list[ast.expr] = []
    for value in values:
        if isinstance(value, ast.Starred):
            nested = (
                literal_arguments(
                    value.value.elts,
                    known_before_dynamic=max(
                        0, known_before_dynamic - len(result)
                    ),
                )
                if isinstance(value.value, ast.Tuple | ast.List)
                else None
            )
            if nested is None and len(result) < known_before_dynamic:
                return None
            result.extend(nested or ())
        else:
            result.append(value)
    return result


def literal_truth(expression: ast.expr) -> bool | None:
    if isinstance(expression, ast.Constant):
        return bool(expression.value)
    if empty_iterable(expression):
        return False
    if isinstance(expression, ast.UnaryOp) and isinstance(
        expression.op, ast.Not
    ):
        value = literal_truth(expression.operand)
        return not value if value is not None else None
    return None


def empty_iterable(expression: ast.expr) -> bool:
    if isinstance(expression, ast.List | ast.Tuple | ast.Set):
        return all(
            isinstance(item, ast.Starred) and empty_iterable(item.value)
            for item in expression.elts
        )
    if isinstance(expression, ast.Dict):
        return all(
            key is None
            and isinstance(value, ast.Dict)
            and empty_iterable(value)
            for key, value in zip(
                expression.keys, expression.values, strict=True
            )
        )
    return (
        isinstance(expression, ast.Constant)
        and isinstance(expression.value, str | bytes)
        and not expression.value
    )
