# 13. Module Buckets

<!-- example-source: examples/data/04_s3/13_module_buckets.py -->

Check the same report in two modules with separate S3 settings.

Set `CATALOG_STORAGE__BUCKET` and `ORDERS_STORAGE__BUCKET` to two test buckets.
Each module can also set its own `STORAGE__REGION` and `STORAGE__ENDPOINT`.
The example only checks whether `report.csv` exists.

Save the source as `13_module_buckets.py` and [configure AWS credentials](../../../../guide/s3.md#credentials).
The recorded output shows what to set when no buckets are configured.

```bash
pip install 'fastsprout[modular,s3]'
export CATALOG_STORAGE__BUCKET=catalog-reports
export ORDERS_STORAGE__BUCKET=orders-reports
python 13_module_buckets.py
```

## Source

```{.python}
--8<-- "examples/data/04_s3/13_module_buckets.py"
```

## Result

```text
Set CATALOG_STORAGE__BUCKET and ORDERS_STORAGE__BUCKET.
```
