"""Use the same service package in an existing project or a new module."""

from typing import Literal, NamedTuple

__all__ = ["ServiceSource", "module_files"]


class ServiceSource(NamedTuple):
    interface: Literal["rest", "grpc"]
    schemas: str
    actions: str
    tests: str

    def files(self) -> dict[str, str]:
        return {
            "__init__.py": "",
            "contracts/__init__.py": "",
            "contracts/schemas.py": self.schemas,
            "actions/__init__.py": "",
            "actions/service.py": self.actions,
        }


def module_files(
    service: ServiceSource, package: str, name: str
) -> dict[str, str]:
    root = f"src/{package}"
    adapter = service.interface.upper()
    return {
        "README.md": f"# {name}\n\nRun `fastsprout boot run --application {package}.boot:boot` after installing the runtime extra. Replace the unimplemented actions in `actions/service.py`.\n",
        f"{root}/__init__.py": f"from .facade import {name}Facade\n__all__ = ['{name}Facade']\n",
        f"{root}/py.typed": "",
        f"{root}/domain/__init__.py": "",
        f"{root}/settings/__init__.py": f"""from fastsprout.modular import BaseSettings
__all__ = ["{name}Settings"]
class {name}Settings(BaseSettings): pass
""",
        f"{root}/facade/__init__.py": f"""from fastsprout.modular import Facade
from ..settings import {name}Settings
__all__ = ["{name}Facade","{name}Settings"]
class {name}Facade(Facade): pass
""",
        **{
            f"{root}/{path}": text
            for path, text in service.files().items()
            if path != "__init__.py"
        },
        f"{root}/module.py": f"""from fastsprout.modular import Module
from .actions import service as service
from .facade import {name}Facade
from .settings import {name}Settings
__all__ = ["module"]
module: Module[{name}Facade, type[{name}Settings]] = Module({name}Facade, {name}Settings)
""",
        f"{root}/boot.py": f"""from fastsprout.boot import Boot
from fastsprout.interfaces.common import Network
from fastsprout.interfaces.{service.interface} import {adapter}
from .module import module
__all__ = ["boot"]
boot: Boot = Boot(Network({adapter}()), modules=(module,))
""",
        "src/tests/__init__.py": "",
        "src/tests/test_operations.py": f"""from {package}.boot import boot
{service.tests.replace("{package}", package)}

def test_boot() -> None:
    assert boot.adapters
""",
    }
