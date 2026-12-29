# 1. Dashboard

<!-- example-source: examples/interfaces/tui/02_views/01_dashboard.py -->

Compose two active facades in a split view.

Save as dashboard.py and run `fastsprout boot run --application dashboard:boot`.
Press F6 for today's dispatch count or Tab to focus the other panel.

## Source

```{.python}
--8<-- "examples/interfaces/tui/02_views/01_dashboard.py"
```

## Result

```text
/dispatch /returns
/dispatch
┏━━━━━━━┓
┃ Count ┃
┡━━━━━━━┩
│ 12    │
└───────┘
```
