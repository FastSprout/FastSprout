# 9. Temporary Prefix

<!-- example-source: examples/data/04_s3/09_temporary_prefix.py -->

Keep a published object and discard the temporary keys used to build it.

Save the two files below as `09_temporary_prefix.py` and `common.py` in the same directory.
Set `FILES_BUCKET` and [configure AWS credentials](../../../../guide/s3.md#credentials) to use S3.
The recorded output comes from a run without a bucket.

```bash
pip install 'fastsprout[modular,s3]'
python 09_temporary_prefix.py
```

## Source

```{.python}
--8<-- "examples/data/04_s3/09_temporary_prefix.py"
```

## Shared setup

`common.py`

```{.python}
--8<-- "examples/data/04_s3/common.py"
```

## Result

```text
['published.csv']
Draft exists False
```
