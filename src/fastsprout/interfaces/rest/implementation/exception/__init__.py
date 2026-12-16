"""Static HTTP exception analysis."""

from .analysis import (
    declared_http_errors,
    exception_cases,
    source_exception_cases,
    status_codes,
)

__all__ = [
    "declared_http_errors",
    "exception_cases",
    "source_exception_cases",
    "status_codes",
]
