# 4. Object Reader

<!-- example-source: examples/data/04_s3/04_object_reader.py -->

Inspect the object size and read only its first four bytes.

Save the two files below as `04_object_reader.py` and `common.py` in the same directory.
Set `FILES_BUCKET` and [configure AWS credentials](../../../../guide/s3.md#credentials) to use S3.
The recorded output comes from a run without a bucket.

```bash
pip install 'fastsprout[modular,s3]'
python 04_object_reader.py
```

## Source

```{.python}
--8<-- "examples/data/04_s3/04_object_reader.py"
```

## Shared setup

`common.py`

```{.python}
--8<-- "examples/data/04_s3/common.py"
```

## Result

```text
9 bytes
b'%PDF'
```
