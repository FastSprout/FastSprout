# 7. Multipart Upload

<!-- example-source: examples/data/04_s3/07_multipart_upload.py -->

Write six MiB in one-MiB chunks to trigger a multipart upload on S3.

Save the two files below as `07_multipart_upload.py` and `common.py` in the same directory.
Set `FILES_BUCKET` and [configure AWS credentials](../../../../guide/s3.md#credentials) to use S3.
The recorded output comes from a run without a bucket.

```bash
pip install 'fastsprout[modular,s3]'
python 07_multipart_upload.py
```

## Source

```{.python}
--8<-- "examples/data/04_s3/07_multipart_upload.py"
```

## Shared setup

`common.py`

```{.python}
--8<-- "examples/data/04_s3/common.py"
```

## Result

```text
6291456 bytes
```
