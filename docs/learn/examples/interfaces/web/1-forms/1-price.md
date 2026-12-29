# 1. Price

<!-- example-source: examples/interfaces/web/01_forms/01_price.py -->

Calculate a price in a NiceGUI form generated from the request schema.

Save the source as `prices.py`. Run the action directly or start the server.

```bash
pip install 'fastsprout[web]'
python prices.py
fastsprout boot run --application prices:boot
```

Open `http://127.0.0.1:8000/web/`.

## Source

```{.python}
--8<-- "examples/interfaces/web/01_forms/01_price.py"
```

## Result

```text
total=36
```
