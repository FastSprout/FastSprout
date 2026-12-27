# TUI

Use `TUI()` to run actions in a full-screen terminal. FastSprout builds a
form from each request schema and keeps results in a scrollable history.
A [Console](console.md) can also run the same actions from a shell.

## Open your first form

Install `fastsprout[tui]` and save the [booking example](../learn/examples/interfaces/tui/1-commands/4-form.md)
as `booking.py`. Start the application from that directory.

```bash
pip install 'fastsprout[tui]'
fastsprout boot run --application booking:boot
```

1. Type `/book --room studio` and press Enter. The form keeps the room and asks for the missing seat count.
2. Enter `0` and press Ctrl+R. The validation error appears in the form.
3. Replace zero with `3` and press Ctrl+R. The history shows `studio` and a total of `24`.

Enter `/book --room studio --seats 3` to skip the form. Press Ctrl+Q to quit.
Running `python booking.py` instead performs the example's headless form check.

## Choose a screen

| Workflow | Example | First interaction |
| --- | --- | --- |
| Search commands and complete options | [Stock](../learn/examples/interfaces/tui/1-commands/1-stock.md) | Type `/stock` and press Tab. |
| Submit a partial request | [Booking form](../learn/examples/interfaces/tui/1-commands/4-form.md) | Enter `/book --room studio`. |
| Cancel a stream | [Countdown](../learn/examples/interfaces/tui/1-commands/3-progress.md) | Enter `/countdown --seconds 10` and press Esc. |
| Display binary data | [Image](../learn/examples/interfaces/tui/1-commands/2-image.md) | Enter `/palette`. |
| Arrange two modules | [Dashboard](../learn/examples/interfaces/tui/2-views/1-dashboard.md) | Press F6 to run the dispatch action. |
| Edit database rows | [Library](../learn/examples/interfaces/tui/2-views/2-library.md) | Press `a` to add a book. |
| Inspect a cluster snapshot | [Pod browser](#browse-pods-with-vim-keys) | Search for `worker`. |
| Review code | [Review console](#build-a-code-review-console) | Enter `/rules`. |
| Change session state | [Task queue](#bind-keys-to-service-actions) | Press F7 to finish the next job. |

## Bind keys to service actions

Use `@tui` for a prompt-only command. Use `@cli` to make the same command
available in both interfaces. For a dashboard, declare a `View` and yield
the active services or actions that belong on screen.

The [task queue](../learn/examples/interfaces/tui/3-applications/3-task-queue.md)
keeps the jobs on a service. The view binds keys directly to its actions.

```{.python}
--8<-- "examples/interfaces/tui/03_applications/03_task_queue.py:dispatch-view"
```

Press F6, F7 and F6 again. The same service instance now holds two jobs.
Restart the application to get a new queue. The example uses
`BaseTestTUI` to press F7 and check the active service without a display.

For two modules on one screen, the [dashboard](../learn/examples/interfaces/tui/2-views/1-dashboard.md)
places a facade and a selected service side by side in `Horizontal`.
A focused table handles local keys first. Text inputs keep printable keys
for editing.

## Build a terminal application

Choose the screen that matches your workflow. A K9s-style browser starts with
a table and follows the selected row. A Codex-style console starts with a
prompt and appends results as they arrive. Both examples use the same
`Console(CLI(), TUI(...))` entry point. Run either file in a terminal to open
its screen, or pass arguments to run one command.

### Browse pods with Vim keys

![Pod browser with the failing worker selected and seven restarts in the row](../assets/tui-pods.png)

[Open the complete pod browser](../learn/examples/interfaces/tui/3-applications/1-pod-browser.md)
and save the source as `pods.py`. Use a FastSprout build with `Console`.

```bash
pip install 'fastsprout[tui,testing-data]'
python pods.py
```

The example seeds ten rows in temporary SQLite. It works offline and
never connects to Kubernetes. Find the pod that keeps restarting.

1. Press `j` and `k` to move between rows. Press `/`, type `worker` and press
   Enter to select the matching row.
2. Press Enter again to inspect the pod. The worker in `store` shows
   `CrashLoopBackOff` and seven restarts. The Events section explains why the next restart is delayed.
3. Press Esc to return to the table and Ctrl+Q to quit. Run the command
   below to get the same alert in a pipeline.

```bash
python pods.py pods | python -m json.tool
```

![Describe view for the worker pod with container readiness and the BackOff warning](../assets/tui-detail.png)

- `PodEntity` defines the columns. `PodsService` reads the rows and its
  `alerts` action selects pods whose status differs from `Running`.
- `PodBrowser.compose()` yields `pods.list` and `pods.get` from the active
  facade. FastSprout combines them into one table with details. Adding
  records, editing and deletion are absent from this view. Enforce access
  to the underlying data separately.
- `TUI(PodBrowser, vim=True)` handles navigation and search. The CLI exposes
  the single command of `PodsService` as `pods`. Both use the same snapshot
  during a run.

To use cluster data, replace the sample rows with a snapshot from
your provider. Keep cluster credentials and API calls out of the view.
This example takes one snapshot per launch. It does not watch for changes.

### Build a code review console

![Review history with two local rules, a finding on line one and a clean second review](../assets/tui-review.png)

[Open the complete review console](../learn/examples/interfaces/tui/3-applications/2-code-review.md)
and save the source as `review.py`. This example needs only `fastsprout[tui]`.

```bash
python review.py
```

Enter these commands one at a time. The history keeps the earlier findings
visible while you try a different snippet.

```text
/rules
print(token)
return 42
```

The history pairs each snippet with its result. The first review flags a
debugging call. The second reports no matches.
You can also select `/review` and enter the snippet at the same prompt.
For a command with an explicit argument, type `/review --code 'print(token)'`.
Ctrl+L clears history and Ctrl+Q exits.

To see how a stream reaches another program, run this Bash command with two
lines of input.

```bash
python review.py review --code $'print(token)\nbreakpoint()' | cat
```

The action yields one `FindingSchema` per match. The TUI renders each
finding in its history. A pipe receives one JSON object per line. Neither
interface waits for a complete list of findings.

The sample checks line prefixes locally. It never executes the snippet or
sends it to a model. To connect a model, keep the prompt and result handling
in `ReviewApp` and replace the loop in `review` with an async provider
that yields typed findings. Pass the provider through `fastsprout.core.Depends`.
Let cancellation reach the provider so pressing Esc stops the request.

To publish either application under its own command name, follow
[Ship CLI and TUI in one wheel](console.md).
For the pod browser, expose a synchronous entry point that also opens the
database context used by `main()`.

## Manage records

The [library](../learn/examples/interfaces/tui/2-views/2-library.md) uses
`fastsprout[tui,testing-data]` and temporary SQLite. Save the file as
`library.py` and run `python -c "import library; library.run()"`. Closing
the application discards the rows.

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

Return `ImageSchema(data=content, alt="Front cover")` with encoded image
bytes. The [palette example](../learn/examples/interfaces/tui/1-commands/2-image.md)
uses an embedded image. The history displays the description and colored
half-blocks. For a fixed panel, yield `Image("cover.png")` in a view.

## Customize the application

Pass a `TUIApp` subclass to `TUI(app=...)`. The
[countdown](../learn/examples/interfaces/tui/1-commands/3-progress.md) overrides
`render_result` for each tick. The review console renders snippets as literal `Text` so
brackets in Python code stay visible. The pod browser uses `DataTable` row
selection and loads details when you press Enter. The dashboard sets the
theme and panel border with typed
`widget.styles` properties.
