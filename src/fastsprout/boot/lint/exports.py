"""Require explicit exports for FastSprout library modules and facades."""

from pathlib import Path

import astroid.nodes as nodes
from astroid.exceptions import AstroidImportError
from astroid.util import safe_infer
from pylint.checkers import BaseChecker
from pylint.lint import PyLinter
from pylint.typing import MessageDefinitionTuple

from .modular import module_contract_entries

__all__ = ["ModuleExportsChecker"]

LIBRARY_ROOT = Path(__file__).resolve().parents[2]


def declares_all(module: nodes.Module) -> bool:
    return any(
        isinstance(binding.parent, nodes.Assign | nodes.AnnAssign)
        and binding.parent.value is not None
        and binding.scope() is module
        for binding in module.locals.get("__all__", ())
    )


class ModuleExportsChecker(BaseChecker):
    name = "module-exports"

    def __init__(self, linter: PyLinter) -> None:
        super().__init__(linter)
        self.msgs: dict[str, MessageDefinitionTuple] = {
            "C9501": (
                "Library module must define __all__",
                "missing-module-all",
                "Declare the public exports, including an empty list for modules without exports.",
            ),
            "C9503": (
                "%s is not exported by %s.__all__",
                "import-outside-all",
                "Import only names declared in the source module's __all__.",
            ),
        }

    def open(self) -> None:
        self.facades: set[str] = {
            entry.value.partition(":")[0].strip()
            for entry in module_contract_entries()
        }

    def visit_module(self, node: nodes.Module) -> None:
        if (
            node.name in self.facades
            or (
                node.file is not None
                and Path(node.file).resolve().is_relative_to(LIBRARY_ROOT)
            )
        ) and not declares_all(node):
            self.add_message("missing-module-all", node=node, line=1)

    def visit_importfrom(self, node: nodes.ImportFrom) -> None:
        try:
            module = node.do_import_module()
        except AstroidImportError:
            return
        declared = declares_all(module)
        if not declared and module.name not in self.facades:
            return
        exports = self.exported_names(module) if declared else set()
        for name, _ in node.names:
            if (name != "*" and name not in exports) or not declared:
                self.add_message(
                    "import-outside-all", node=node, args=(name, module.name)
                )

    def visit_attribute(self, node: nodes.Attribute) -> None:
        if not self.facades:
            return
        root = node.expr
        while isinstance(root, nodes.Attribute):
            root = root.expr
        if not isinstance(root, nodes.Name) or not any(
            isinstance(binding, nodes.Import | nodes.ImportFrom)
            for binding in root.lookup(root.name)[1]
        ):
            return
        module = safe_infer(node.expr)
        if (
            isinstance(module, nodes.Module)
            and module.name in self.facades
            and (
                not declares_all(module)
                or node.attrname not in self.exported_names(module)
            )
        ):
            self.add_message(
                "import-outside-all",
                node=node,
                args=(node.attrname, module.name),
            )

    def exported_names(self, module: nodes.Module) -> set[str]:
        exports = set(module.wildcard_import_names())
        for call in module.nodes_of_class(nodes.Call):
            exports.update(self.added_exports(call))
        for assignment in module.nodes_of_class(nodes.AugAssign):
            if (
                assignment.scope() is module
                and isinstance(assignment.target, nodes.AssignName)
                and assignment.target.name == "__all__"
                and assignment.op == "+="
            ):
                exports.update(self.sequence_names(assignment.value))
        return exports

    def added_exports(self, call: nodes.Call) -> set[str]:
        function = call.func
        if not (
            call.scope() is call.root()
            and isinstance(function, nodes.Attribute)
            and isinstance(function.expr, nodes.Name)
            and function.expr.name == "__all__"
            and len(call.args) == 1
        ):
            return set()
        if function.attrname == "extend":
            return self.sequence_names(call.args[0])
        value = safe_infer(call.args[0])
        if (
            function.attrname == "append"
            and isinstance(value, nodes.Const)
            and isinstance(value.value, str)
        ):
            return {value.value}
        return set()

    def sequence_names(self, node: nodes.NodeNG) -> set[str]:
        value = safe_infer(node)
        if not isinstance(value, nodes.List | nodes.Tuple):
            return set()
        return {
            element.value
            for item in value.elts
            if isinstance(element := safe_infer(item), nodes.Const)
            and isinstance(element.value, str)
        }
