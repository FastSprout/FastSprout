# 12. Between Buckets

<!-- example-source: examples/data/04_s3/12_between_buckets.py -->

Copy an invoice and move a batch to a second bucket.

Set `FILES_ARCHIVE_BUCKET` to a different bucket on the same endpoint.
The example uses a temporary prefix in each bucket and cleans up both on exit.

Save the two files below as `12_between_buckets.py` and `common.py` in the same directory.
Set `FILES_BUCKET` and [configure AWS credentials](../../../../guide/s3.md#credentials) to use S3.
The recorded output comes from a run without a bucket.

```bash
pip install 'fastsprout[modular,s3]'
python 12_between_buckets.py
```

## Source

```{.python}
--8<-- "examples/data/04_s3/12_between_buckets.py"
```

## Shared setup

`common.py`

```{.python}
--8<-- "examples/data/04_s3/common.py"
```

## Result

```text
Set FILES_BUCKET and FILES_ARCHIVE_BUCKET to two test buckets.
```
