# 3. Progress

<!-- example-source: examples/interfaces/tui/01_commands/03_progress.py -->

Watch a stream and cancel a running action.

Run `python 03_progress.py` in a terminal. Enter `/countdown --seconds 10`, press Esc and start another countdown.

Save the source as `03_progress.py`.

```bash
python 03_progress.py countdown --seconds 2
```

## Source

```{.python}
--8<-- "examples/interfaces/tui/01_commands/03_progress.py"
```

## Result

```text
{"remaining":2}
{"remaining":1}
{"remaining":0}
```
