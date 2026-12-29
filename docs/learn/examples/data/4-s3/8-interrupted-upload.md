# 8. Interrupted Upload

<!-- example-source: examples/data/04_s3/08_interrupted_upload.py -->

Keep the previous object when an input disappears during a multipart write.

Save the two files below as `08_interrupted_upload.py` and `common.py` in the same directory.
Set `FILES_BUCKET` and [configure AWS credentials](../../../../guide/s3.md#credentials) to use S3.
The recorded output comes from a run without a bucket.

```bash
pip install 'fastsprout[modular,s3]'
python 08_interrupted_upload.py
```

## Source

```{.python}
--8<-- "examples/data/04_s3/08_interrupted_upload.py"
```

## Shared setup

`common.py`

```{.python}
--8<-- "examples/data/04_s3/common.py"
```

## Result

```text
Upload cancelled
b'previous'
```
