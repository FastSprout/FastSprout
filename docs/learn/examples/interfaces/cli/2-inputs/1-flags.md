# 1. Flags

<!-- example-source: examples/interfaces/cli/02_inputs/01_flags.py -->

Turn a boolean default off with a negative flag.

Omit `--no-notify` to keep notifications enabled. Try `--help` after `plan` to see both flag names.

Save the source as `01_flags.py`.

```bash
pip install 'fastsprout[cli]'
python 01_flags.py plan --no-notify
```

## Source

```{.python}
--8<-- "examples/interfaces/cli/02_inputs/01_flags.py"
```

## Result

```text
{"steps":["build","test"]}
```
