"""Concrete public facades with standard Python help."""

import pydoc
from importlib import import_module

__all__ = ["Facade"]


class Facade:
    """Expose a module's public namespace through standard Python help."""

    @classmethod
    def __help__(cls) -> str:
        """Describe the public namespace and contract without activating it."""
        namespace = import_module(cls.__module__)
        public = cls.__name__ in getattr(namespace, "__all__", ())
        return pydoc.plain(pydoc.render_doc(namespace if public else cls))
