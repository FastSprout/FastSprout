"""Installed module fixtures for Boot tests."""

import sys
from importlib import import_module
from pathlib import Path
from types import ModuleType

import pytest


def load_installed_module(name: str) -> ModuleType:
    # These modules are written to the fixture's sys.path during each test.
    return import_module(name)  # pylint: disable=lazy-import


@pytest.fixture
def installed_modules(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delitem(sys.modules, "example_a", raising=False)
    monkeypatch.delitem(sys.modules, "example_b", raising=False)
    monkeypatch.delitem(sys.modules, "public_alias", raising=False)
    (tmp_path / "example_a.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "from fastsprout.core import Depends\n"
        "events = []\n"
        "async def resource():\n"
        "    events.append('open')\n"
        "    try: yield 'A'\n"
        "    finally: events.append('close')\n"
        "class Public(Facade):\n"
        "    def __init__(self, text: str = Depends(resource)):\n"
        "        events.append('init')\n"
        "        self.text = text\n"
        "class IndependentModule:\n"
        "    facade = Public\n"
        "    settings = None\n"
        "    configure = None\n"
        "    def __help__(self): return Public.__help__()\n"
        "module = IndependentModule()\n"
    )
    (tmp_path / "example_b.py").write_text(
        "from fastsprout.modular import Facade, Module\n"
        "from fastsprout.core import Depends\n"
        "from pydantic_settings import BaseSettings\n"
        "from example_a import Public as A\n"
        "events = []\n"
        "class Settings(BaseSettings):\n"
        "    suffix: str\n"
        "def configure(injector):\n"
        "    events.append('configured')\n"
        "    injector.dependency_providers[str] = lambda: ''\n"
        "class Public(Facade):\n"
        "    def __init__(self, dep: A = Depends(), settings: Settings = Depends(), extra: str = Depends()):\n"
        "        self.result = dep.text + settings.suffix + extra\n"
        "        self.settings = settings\n"
        "module = Module(Public, Settings(suffix='B'), configure=configure)\n"
    )
    for name, dependency in (
        ("a", ""),
        ("b", "Requires-Dist: example-a>=1\n"),
    ):
        info = tmp_path / f"example_{name}-1.0.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(
            f"Metadata-Version: 2.1\nName: example-{name}\nVersion: 1.0\n{dependency}"
        )
        (info / "entry_points.txt").write_text(
            f"[fastsprout.modules]\n{name} = example_{name}:Public\n"
            f"[fastsprout.implementations]\n{name} = example_{name}:module\n"
        )
        (info / "RECORD").write_text(f"example_{name}.py,,\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    return tmp_path
