"""Detect shared class actions exposed by structural facade properties."""

from pathlib import Path

import astroid
import pytest
from astroid.exceptions import AstroidError

from fastsprout.boot.lint.shared_facade import class_capability
from tests.tools.test_pylint import lint


@pytest.mark.parametrize(
    ("body", "reported"),
    [
        (
            "_read = Read()\n    @property\n    def read(this): return this._read",
            True,
        ),
        (
            "_read = Read()\n    @cached_property\n    def read(self): return self._read",
            True,
        ),
        (
            "_read = Read()\n    @property\n    def read(self):\n"
            "        result = self._read\n        return result",
            True,
        ),
        (
            "_read = PricingService()\n    @property\n    def read(self): return self._read",
            True,
        ),
        (
            "_read = object()\n    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = Read()\n    @property\n    def read(self): return self.other",
            False,
        ),
        (
            "_read = Read()\n    def __init__(self): self._read = Read()\n"
            "    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = Read()\n    def __init__(self): setattr(self, '_read', Read())\n"
            "    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = Read()\n    def __init__(self): setter(self, '_read', Read())\n"
            "    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = Read()\n    def __init__(self): configure(self)\n"
            "    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = Read()\n    def __init__(self): super().__init__()\n"
            "    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = Read()\n    def __init__(self): configure(**options)\n"
            "    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = Read()\n    def __init__(self): object.__setattr__(self, '_read', Read())\n"
            "    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = Read()\n    def __init__(self): self.__dict__['_read'] = Read()\n"
            "    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = Read()\n    def __getattribute__(self, name): return object()\n"
            "    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = Uncertain()\n    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = Descriptor()\n    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = Decorated()\n    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = CustomMetaRead()\n    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = Read()\n    @staticmethod\n    def configure(): object.__setattr__(other, '_read', Read())\n"
            "    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = shared\n    @property\n    def read(self): return self._read",
            False,
        ),
        (
            "_read = Read()\n    @property\n    def read(): return 1",
            False,
        ),
    ],
)
def test_shared_structural_facade_property(
    package: Path, body: str, reported: bool
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from functools import cached_property\n"
        "from fastsprout.actions import Action, action\n"
        "from fastsprout.modular import Module\n"
        "class Read(Action): pass\n"
        "class Meta(type(Action)): pass\n"
        "class CustomMetaRead(Read, metaclass=Meta): pass\n"
        "shared = Read()\n"
        "class Uncertain(Read):\n"
        "    def __new__(cls): return object()\n"
        "class Descriptor(Read):\n"
        "    def __get__(self, instance, owner): return object()\n"
        "def change(cls): return object\n"
        "def configure(value): value._read = Read()\n"
        "setter = setattr\n"
        "@change\n"
        "class Decorated(Read): pass\n"
        "@action\n"
        "class PricingService: pass\n"
        "class Catalog:\n"
        f"    {body}\n"
        "Module(Catalog)\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=shared-facade-action")

    # then
    assert [symbol for symbol, _ in messages] == (
        ["shared-facade-action"] if reported else []
    )


@pytest.mark.parametrize("override", [False, True])
def test_inherited_shared_property_respects_instance_override(
    package: Path, override: bool
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.actions import Action\n"
        "from fastsprout.modular import Module\n"
        "class Read(Action): pass\n"
        "class Base:\n"
        "    _read = Read()\n"
        "    @property\n"
        "    def read(self): return self._read\n"
        "class Catalog(Base):\n"
        + (
            "    def __init__(self): self._read = Read()\n"
            if override
            else "    pass\n"
        )
        + "Module(Catalog)\n"
    )

    # when
    messages = lint(source, "--disable=all", "--enable=shared-facade-action")

    # then
    assert [symbol for symbol, _ in messages] == (
        [] if override else ["shared-facade-action"]
    )


def test_unresolvable_metaclass_is_not_treated_as_known(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = astroid.extract_node("class Catalog: pass")
    assert isinstance(target, astroid.nodes.ClassDef)

    def fail() -> None:
        raise AstroidError()

    monkeypatch.setattr(target, "metaclass", fail)
    assert not class_capability(target, "read")


@pytest.mark.parametrize(
    ("configuration", "reported"),
    [
        ("", True),
        (", configure=None", True),
        (", configure=configure", True),
        (", configure=unknown", False),
        (", **options", False),
    ],
)
@pytest.mark.parametrize("fresh", [False, True])
@pytest.mark.parametrize("custom_meta", [False, True])
def test_configured_facade_provider_is_not_guessed(
    package: Path,
    configuration: str,
    reported: bool,
    fresh: bool,
    custom_meta: bool,
) -> None:
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.actions import Action\n"
        "from fastsprout.modular import Module\n"
        "class Read(Action): pass\n"
        "class Meta(type): pass\n"
        f"class Catalog{'(metaclass=Meta)' if custom_meta else ''}:\n"
        "    _read = Read()\n"
        "    @property\n"
        f"    def read(self): return {'Read()' if fresh else 'self._read'}\n"
        "def configure(injector): pass\n"
        f"Module(Catalog{configuration})\n"
    )
    symbol = "fresh-facade-service" if fresh else "shared-facade-action"
    messages = lint(source, "--disable=all", f"--enable={symbol}")
    assert [message for message, _ in messages] == (
        [symbol] if reported and not custom_meta else []
    )


@pytest.mark.parametrize(
    ("body", "reported"),
    [
        ("injector.dependency_providers[Other] = provider", True),
        ("injector.dependency_providers[provider] = lambda: None", True),
        ("injector.dependency_overrides[Other] = lambda: None", True),
        ("injector.dependency_overrides[Catalog] = provider", False),
        ("injector.dependency_providers[Alias] = provider", False),
        ("injector.dependency_providers[replaced] = provider", False),
        ("injector.dependency_providers[Replaced] = provider", False),
        ("injector.dependency_providers[unknown] = provider", False),
        ("injector.dependency_providers[DynamicKey] = provider", False),
        ("injector.other[Other] = provider", False),
        ("injector.dependency_providers[Other] = make()", False),
        ("change(injector)", False),
    ],
)
@pytest.mark.parametrize("fresh", [False, True])
@pytest.mark.parametrize("custom_meta", [False, True])
def test_independent_configuration_preserves_property_diagnostics(
    package: Path, body: str, reported: bool, fresh: bool, custom_meta: bool
) -> None:
    # given
    source = package / "catalog.py"
    source.write_text(
        "from fastsprout.actions import Action\n"
        "from fastsprout.modular import Module\n"
        "class Read(Action): pass\n"
        "class Other: pass\n"
        "class Meta(type): pass\n"
        "class DynamicKey(metaclass=Meta): pass\n"
        f"class Catalog{'(metaclass=Meta)' if custom_meta else ''}:\n"
        "    _read = Read()\n"
        "    @property\n"
        f"    def read(self): return {'Read()' if fresh else 'self._read'}\n"
        "Alias = Catalog\n"
        "def provider(): return None\n"
        "def replace(value): return Catalog\n"
        "@replace\n"
        "def replaced(): pass\n"
        "@replace\n"
        "class Replaced: pass\n"
        "def configure(injector):\n"
        f"    {body}\n"
        "Module(Catalog, configure=configure)\n"
    )
    symbol = "fresh-facade-service" if fresh else "shared-facade-action"

    # when
    messages = lint(source, "--disable=all", f"--enable={symbol}")

    # then
    assert [message for message, _ in messages] == (
        [symbol] if reported and not custom_meta else []
    )
