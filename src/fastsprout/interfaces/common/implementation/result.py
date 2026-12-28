"""Rich result views shared by terminal interfaces."""

from pydantic_core import to_jsonable_python
from rich.pretty import Pretty
from rich.table import Table
from rich.text import Text

__all__ = ["result_view"]


def cell(value: object) -> Text | Pretty:
    return Text(value) if isinstance(value, str) else Pretty(value)


def result_view(value: object) -> Table | Pretty:
    """Render the public Pydantic representation without interpreting markup."""
    data = to_jsonable_python(value)
    rows = data if isinstance(data, list) else [data]
    if not rows or not all(isinstance(row, dict) and row for row in rows):
        return Pretty(data)
    columns = dict.fromkeys(key for row in rows for key in row)
    table = Table(header_style="bold cyan")
    for name in columns:
        table.add_column(Text(name.replace("_", " ").title()))
    for row in rows:
        table.add_row(*(cell(row.get(name, "")) for name in columns))
    return table
