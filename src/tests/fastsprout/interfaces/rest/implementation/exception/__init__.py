from pathlib import Path
from runpy import run_path
from types import FunctionType
from warnings import catch_warnings


def finally_cases(**globals_: object) -> dict[str, FunctionType]:
    fixture = Path(__file__).with_name("finally_cases.py.txt")
    with catch_warnings(record=True):
        cases = run_path(str(fixture), init_globals=globals_)
    return {
        name: case
        for name, case in cases.items()
        if isinstance(case, FunctionType)
    }
