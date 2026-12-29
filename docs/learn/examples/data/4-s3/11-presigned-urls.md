# 11. Presigned URLs

<!-- example-source: examples/data/04_s3/11_presigned_urls.py -->

Grant direct upload and download access to one object for five minutes.

Save the two files below as `11_presigned_urls.py` and `common.py` in the same directory.
Set `FILES_BUCKET` and [configure AWS credentials](../../../../guide/s3.md#credentials) to use S3.
The recorded output comes from a run without a bucket.

```bash
pip install 'fastsprout[modular,s3]'
python 11_presigned_urls.py
```

## Source

```{.python}
--8<-- "examples/data/04_s3/11_presigned_urls.py"
```

## Shared setup

`common.py`

```{.python}
--8<-- "examples/data/04_s3/common.py"
```

## Result

```text
Set FILES_BUCKET and configure AWS credentials to sign URLs.
```
