# 4. Form

<!-- example-source: examples/interfaces/tui/01_commands/04_form.py -->

Fill a request form from a partial command.

Save as `booking.py`. Run `fastsprout boot run --application booking:boot`
and enter `/book --room studio`. Type a seat count and press Ctrl+R.
Use zero to see the validation error, then correct the count in place.

## Source

```{.python}
--8<-- "examples/interfaces/tui/01_commands/04_form.py"
```

## Result

```text
Available actions
/book
/book
┏━━━━━━━━┳━━━━━━━┓
┃ Room   ┃ Total ┃
┡━━━━━━━━╇━━━━━━━┩
│ studio │ 24    │
└────────┴───────┘
```
