# 1. Stream

<!-- example-source: examples/interfaces/cli/04_output/01_stream.py -->

Emit one JSON object per batch.

Redirect the JSON Lines stream to a file or pipe it through `tee`.
See the [Bash pipeline](../../../../../guide/cli.md#pipe-results-between-commands) for both commands together.

Save the source as `01_stream.py`.

```bash
pip install 'fastsprout[cli]'
python 01_stream.py --output json batches --units 7
```

## Source

```{.python}
--8<-- "examples/interfaces/cli/04_output/01_stream.py"
```

## Result

```text
{"start":1,"end":3}
{"start":4,"end":6}
{"start":7,"end":7}
```
