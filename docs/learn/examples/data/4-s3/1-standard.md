# 1. Standard

<!-- example-source: examples/data/04_s3/01_standard.py -->

Write an object and read it back from the same bucket.

Save the two files below as `01_standard.py` and `common.py` in the same directory.
Set `FILES_BUCKET` and [configure AWS credentials](../../../../guide/s3.md#credentials) to use S3.
The recorded output comes from a run without a bucket.

```bash
pip install 'fastsprout[modular,s3]'
python 01_standard.py
```

## Source

```{.python}
--8<-- "examples/data/04_s3/01_standard.py"
```

## Shared setup

`common.py`

```{.python}
--8<-- "examples/data/04_s3/common.py"
```

## Result

```text
Hello from FastSprout.
```
