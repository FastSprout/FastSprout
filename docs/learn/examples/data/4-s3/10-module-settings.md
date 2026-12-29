# 10. Module Settings

<!-- example-source: examples/data/04_s3/10_module_settings.py -->

Open an S3 client for each action using the module's settings.

Save the two files below as `10_module_settings.py` and `common.py` in the same directory.
Set `FILES_BUCKET` and [configure AWS credentials](../../../../guide/s3.md#credentials) to use S3.
The recorded output comes from a run without a bucket.

```bash
pip install 'fastsprout[modular,s3]'
python 10_module_settings.py
```

## Source

```{.python}
--8<-- "examples/data/04_s3/10_module_settings.py"
```

## Shared setup

`common.py`

```{.python}
--8<-- "examples/data/04_s3/common.py"
```

## Result

```text
Set FILES_BUCKET to run the service against S3.
```
