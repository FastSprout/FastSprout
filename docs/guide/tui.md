# TUI

Open existing `@cli` commands in a full-screen terminal with `TUI()`. FastSprout
builds a form from the request model and displays the result in a scrollable
history. The same service can also provide one-shot CLI commands.

## Open the warehouse

Install `pip install 'fastsprout[tui]'` and save this example as `warehouse.py`.

```{.python}
--8<-- "examples/interfaces/tui/01_commands/01_stock.py"
```

From the directory containing the file, run the interactive application.

```bash
fastsprout boot run --application warehouse:boot
```

1. Type `/stock levels` and press Enter. The table shows five units in North and
   eight in South.
2. Type `/stock forecast` and press Enter. Enter `0` for quantity to see the validation
   error. Your input stays in the form.
3. Replace the quantity with `3`. Use Tab to move to Region, select South
   and press Ctrl+R. The result shows eleven units.

To get the same forecast in a script, run the CLI entry point.

```bash
python warehouse.py stock forecast --quantity 3 --region South
```

You can also type `/stock forecast --quantity 3 --region South` in the
prompt. Press Tab to complete a command or option. Add `--help` to see
its fields. Omit a required value to open the form with the other values
filled in. Each Boot instance runs one terminal interface at a time.
Use `@tui` for commands available only in the interactive prompt.

## Compose a dashboard

A `View` chooses what appears on screen. Yield a facade to include all its
public groups, or use `self.get(SupportFacade).returns` to select one group
from its active instance. Boot resolves the dependencies. Each nested service
contributes a segment to the command path. A top-level service with one
action uses its service name alone.

Save the following as `dashboard.py` and run
`fastsprout boot run --application dashboard:boot`.

```{.python}
--8<-- "examples/interfaces/tui/02_views/01_dashboard.py"
```

The `Panels` widget groups both modules. `OperationsApp` sets the theme and
border so the services can run unchanged outside the terminal.

Press F6 to run the dispatch action. A binding pairs a literal key with
an action reference and a label. A focused table handles its local keys
first. Text fields keep printable keys for editing.

## Manage records

Install `pip install 'fastsprout[tui,testing-data]'` for this SQLite example.
Save it as `library.py` and run `python -c "import library; library.run()"`.
The example uses a temporary database. Records last until you quit.

```{.python}
--8<-- "examples/interfaces/tui/02_views/02_library.py"
```

The generated table uses the operations enabled on the DataS instance.
To show only the list and details, replace the body of `Library.compose`
with these lines.

```python
books = self.get(LibraryFacade).books
yield books.list
yield books.get
```

The table sorts and pages the returned records locally, 50 rows per page.
Search runs on the current page. Press `f` to submit the configured filter
schema to DataS. After a successful write, the table reloads and restores the
selected identifier if it still exists.

| Key | Table action |
| --- | --- |
| `?` | Show available operations and shortcuts. |
| `j` / `k`, `h` / `l` | Move between rows and columns in Vim mode. |
| `gg` / `G`, Ctrl+D / Ctrl+U | Jump to the first or last row, or move half a screen. |
| `[` / `]` | Change pages. |
| `/`, `n` / `N` | Search, then move between matches. |
| Enter / Esc | Open details or return to the table. |
| `a` / `i` / `dd` | Add, edit or request deletion in Vim mode. Confirm deletion explicitly. |
| `v`, `b` / `x` | Mark records, then edit or delete the selection. |
| `:` | Focus the command prompt. |

Run `python library.py` for a headless check. The test drives the same
view with Textual Pilot and reads the new book through the active facade.

## Keyboard controls

| Key | Action |
| --- | --- |
| `/` | Show available commands. Keep typing to filter. |
| Up / Down | Move through matches. |
| Enter | Open the highlighted action or submit a text field. Actions without input run immediately. |
| Tab / Shift+Tab | Move between fields and buttons. |
| Ctrl+R | Submit the form. |
| Esc | Close a form, clear the search or cancel the running action. |
| Ctrl+L | Clear the result history. |
| Ctrl+Q | Quit and release module resources. |

## Request fields and results

The form uses selection lists for booleans, enums and `Literal` values.
For nested models, lists and mappings, enter JSON. Blank fields use the
model defaults. Pydantic checks the request before the action runs.
FastSprout resolves `Depends` arguments outside the form.

A single model gives one table row. A list of models gives one table.
Async streams display each item as it arrives.

## Show an image

Return `ImageSchema(data=content, alt="Front cover")` from an action.
Pass encoded image bytes, such as a PNG or JPEG. The history shows the
description followed by colored half-blocks. This also works for each
image yielded by a stream. A string containing a filename stays text.

```{.python}
--8<-- "examples/interfaces/tui/01_commands/02_image.py"
```

For a fixed panel, yield an `Image` widget in a view. Supply a trusted
local file. The widget selects a graphics protocol when the terminal
supports one and falls back to characters otherwise.

```python
from fastsprout.interfaces.tui import ComposeResult, Image, View


class Cover(View):
    def compose(self) -> ComposeResult:
        yield Image("cover.png")
```

## Customize the application

Pass a `TUIApp` subclass to `TUI(app=...)`. The warehouse example changes
the window title. You can also add a keyboard shortcut
and customize how a result appears.

```{.python}
class StockApp(TUIApp):
    TITLE = "Warehouse"
    BINDINGS = [("ctrl+b", "browse", "Browse")]

    def action_browse(self) -> None:
        self.prompt.focus()
        self.prompt.value = "/stock "

    def render_result(self, value: object) -> str:
        if isinstance(value, StockSchema):
            return f"{value.region} has {value.available} units"
        return str(value)
```

Use `widget.styles` to set styles in Python. Pyright checks property names
and border styles. Textual validates color strings at runtime. For optional
[Textual stylesheets](https://textual.textualize.io/guide/CSS/), the default
view exposes `#history`, `#status`, `#commands` and `#prompt`.

To retain
the built-in table for other results, return `super().render_result(value)`
and use Rich's `RenderableType` as the return annotation.
