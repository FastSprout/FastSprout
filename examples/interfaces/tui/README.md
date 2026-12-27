# TUI Examples

Run `uv run --extra tui fastsprout boot run --application examples.interfaces.tui.01_commands.01_stock:boot` from the repository root.

## 1. Commands

| File | Shows |
| --- | --- |
| [01_commands/01_stock.py](01_commands/01_stock.py) | Browse stock commands and validate a replenishment request. |
| [01_commands/02_image.py](01_commands/02_image.py) | Preview a color palette in the command history. |
| [01_commands/03_progress.py](01_commands/03_progress.py) | Watch a stream and cancel a running action. |
| [01_commands/04_form.py](01_commands/04_form.py) | Fill a request form from a partial command. |

## 2. Views

| File | Shows |
| --- | --- |
| [02_views/01_dashboard.py](02_views/01_dashboard.py) | Compose two active facades in a split view. |
| [02_views/02_library.py](02_views/02_library.py) | Edit books in a temporary SQLite database using Vim keys. |

## 3. Applications

| File | Shows |
| --- | --- |
| [03_applications/01_pod_browser.py](03_applications/01_pod_browser.py) | Find a failing pod in a read-only table with Vim keys. |
| [03_applications/02_code_review.py](03_applications/02_code_review.py) | Stream code review findings into a command history or a pipeline. |
| [03_applications/03_task_queue.py](03_applications/03_task_queue.py) | Work through a queue with keyboard shortcuts and session state. |
