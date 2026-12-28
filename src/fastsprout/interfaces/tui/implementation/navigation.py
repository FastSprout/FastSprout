"""Keyboard navigation and operation shortcuts for a focused table."""

from rich.text import Text
from textual.widgets import DataTable

__all__ = ["choices", "move"]


def choices(
    vim: bool, custom: dict[str, tuple[str, str]], operations: frozenset[str]
) -> dict[str, tuple[str, str]]:
    options = {
        "f5": ("list", "Refresh"),
        "f2": ("create", "Add"),
        "f3": ("patch", "Edit"),
        "delete": ("delete", "Delete"),
        "u": ("update", "Update"),
        "b": ("bulk_patch", "Bulk edit"),
        "x": ("bulk_delete", "Bulk delete"),
        "c": ("bulk_create", "Bulk create"),
        "p": ("bulk_upsert", "Bulk upsert"),
        "w": ("bulk_update", "Bulk update"),
    }
    if vim:
        options.update(
            a=("create", "Add"),
            i=("patch", "Edit"),
            dd=("delete", "Delete"),
        )
    supported = {operation for operation, _ in options.values()} | {"get"}
    options.update(
        {key: pair for key, pair in custom.items() if pair[0] in supported}
    )
    return {key: pair for key, pair in options.items() if pair[0] in operations}


def move(table: DataTable[Text], key: str) -> bool:
    row, col = table.cursor_coordinate
    half = max(1, table.size.height // 2)
    moves = {
        "j": (1, 0),
        "k": (-1, 0),
        "h": (0, -1),
        "l": (0, 1),
        "gg": (-row, 0),
        "G": (table.row_count, 0),
        "ctrl+d": (half, 0),
        "ctrl+u": (-half, 0),
    }
    if key not in moves:
        return False
    dy, dx = moves[key]
    table.move_cursor(
        row=max(0, min(row + dy, table.row_count - 1)),
        column=max(0, min(col + dx, len(table.columns) - 1)),
    )
    return True
