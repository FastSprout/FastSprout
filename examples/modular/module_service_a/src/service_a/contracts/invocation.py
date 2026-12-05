"""Public invocation identity shared by consumers of Service A."""

from fastsprout.core import Schema

__all__ = ["InvocationID"]


class InvocationID(str, Schema):
    """Host-supplied identity propagated through native Context()."""
