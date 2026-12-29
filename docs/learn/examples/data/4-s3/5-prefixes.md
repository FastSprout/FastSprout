# 5. Prefixes

<!-- example-source: examples/data/04_s3/05_prefixes.py -->

List direct children of an S3 prefix and walk the keys below it.

Save the two files below as `05_prefixes.py` and `common.py` in the same directory.
Set `FILES_BUCKET` and [configure AWS credentials](../../../../guide/s3.md#credentials) to use S3.
The recorded output comes from a run without a bucket.

```bash
pip install 'fastsprout[modular,s3]'
python 05_prefixes.py
```

## Source

```{.python}
--8<-- "examples/data/04_s3/05_prefixes.py"
```

## Shared setup

`common.py`

```{.python}
--8<-- "examples/data/04_s3/common.py"
```

## Result

```text
['open', 'paid']
open two.csv
paid one.csv
```
