# 2. Upload

<!-- example-source: examples/data/04_s3/02_upload.py -->

Upload a local file in chunks without loading it all into memory.

Save the two files below as `02_upload.py` and `common.py` in the same directory.
Set `FILES_BUCKET` and [configure AWS credentials](../../../../guide/s3.md#credentials) to use S3.
The recorded output comes from a run without a bucket.

```bash
pip install 'fastsprout[modular,s3]'
python 02_upload.py
```

## Source

```{.python}
--8<-- "examples/data/04_s3/02_upload.py"
```

## Shared setup

`common.py`

```{.python}
--8<-- "examples/data/04_s3/common.py"
```

## Result

```text
['orders.csv']
```
