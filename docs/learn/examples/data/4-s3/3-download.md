# 3. Download

<!-- example-source: examples/data/04_s3/03_download.py -->

Download an object into a local file and check its size.

Save the two files below as `03_download.py` and `common.py` in the same directory.
Set `FILES_BUCKET` and [configure AWS credentials](../../../../guide/s3.md#credentials) to use S3.
The recorded output comes from a run without a bucket.

```bash
pip install 'fastsprout[modular,s3]'
python 03_download.py
```

## Source

```{.python}
--8<-- "examples/data/04_s3/03_download.py"
```

## Shared setup

`common.py`

```{.python}
--8<-- "examples/data/04_s3/common.py"
```

## Result

```text
12 bytes
```
