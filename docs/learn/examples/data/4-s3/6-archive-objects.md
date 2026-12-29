# 6. Archive Objects

<!-- example-source: examples/data/04_s3/06_archive_objects.py -->

Move CSV objects to an archive and keep the other keys in place.

Save the two files below as `06_archive_objects.py` and `common.py` in the same directory.
Set `FILES_BUCKET` and [configure AWS credentials](../../../../guide/s3.md#credentials) to use S3.
The recorded output comes from a run without a bucket.

```bash
pip install 'fastsprout[modular,s3]'
python 06_archive_objects.py
```

## Source

```{.python}
--8<-- "examples/data/04_s3/06_archive_objects.py"
```

## Shared setup

`common.py`

```{.python}
--8<-- "examples/data/04_s3/common.py"
```

## Result

```text
Inbox ['readme.txt']
Archive ['sales.csv']
```
