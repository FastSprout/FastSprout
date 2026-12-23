"""Preserve query validation errors and their public aliases."""

from ..protocols.query_validatorable import QueryValidatorable

__all__ = ["query_validator", "translate_query_error"]


def query_validator(
    original: QueryValidatorable, native: dict[str, str], marker: str
) -> QueryValidatorable:
    reverse = {original_name: alias for alias, original_name in native.items()}

    def validate(
        value: object,
        values: dict[str, object],
        *,
        loc: tuple[str | int, ...] = (),
    ) -> tuple[object, list[dict[str, object]]]:
        result, errors = original(value, values, loc=loc)
        for error in errors:
            translate_query_error(error, value, loc, native, reverse, marker)
        return result, errors

    return validate


def translate_query_error(
    error: dict[str, object],
    value: object,
    loc: tuple[str | int, ...],
    native: dict[str, str],
    reverse: dict[str, str],
    marker: str,
) -> None:
    location = error.get("loc")
    if not isinstance(location, tuple) or location[len(loc) : len(loc) + 1] != (
        marker,
    ):
        return
    location = (*location[: len(loc)], *location[len(loc) + 1 :])
    error["loc"] = location
    if len(location) <= len(loc):
        return
    name = location[len(loc)]
    if not isinstance(name, str):
        return
    if (
        error.get("type") == "extra_forbidden"
        and name in native
        and isinstance(value, dict)
        and name in value
        and native[name] in value
    ):
        name = native[name]
    else:
        name = reverse.get(name, name)
    error["loc"] = (*loc, name, *location[len(loc) + 1 :])
