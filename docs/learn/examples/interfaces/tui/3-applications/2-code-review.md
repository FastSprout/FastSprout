# 2. Code Review

<!-- example-source: examples/interfaces/tui/03_applications/02_code_review.py -->

Stream code review findings into a command history or a pipeline.

Install `fastsprout[tui]`.
Run `python review.py` and enter `/review --code 'print(token)'`.
The example checks Python text locally without executing it or calling a model.

Save the source as `review.py`.

```bash
python review.py review --code 'print(token)'
```

## Source

```{.python}
--8<-- "examples/interfaces/tui/03_applications/02_code_review.py"
```

## Result

```text
{"location":"Line 1","message":"Check for leftover debugging code."}
```
