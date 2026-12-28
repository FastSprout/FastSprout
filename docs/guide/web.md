# Web

Use `@web` to give an action a browser form. NiceGUI renders one input per
request field, shows the action docstring and displays the result. A user
can try a calculation without writing a client.

## Run a form

Save this file as `prices.py`.

```{.python}
--8<-- "examples/interfaces/web/01_forms/01_price.py"
```

```bash
pip install 'fastsprout[web]'
fastsprout boot run --application prices:boot
```

Open [the form](http://127.0.0.1:8000/web/), enter `3` in **Quantity** and
select **Run**. The result is `{"total":36}`. Enter `0` to see the validation
message before the action runs.

Use `Web(prefix="/shop")` to serve the page at `/shop/`. Apply `@web` to
a service to show its actions together. Blank inputs use schema defaults.
Enter lists and nested objects as JSON, for example `["blue", "small"]`. Dependencies stay off the form.

## Share a module with gRPC

Save the following file as `pricing.py`. The two decorators expose the
same calculation. Both callers use the unit price configured at startup.

```{.python}
--8<-- "examples/boot/pricing.py"
```

```bash
pip install 'fastsprout[web,grpc]'
UNIT_PRICE=14 fastsprout boot run --application pricing:boot
```

Enter `3` in the form or [call the gRPC method](grpc.md#inspect-a-running-server)
at `pricing.v0.PricingService/Quote`. Both calculate a total of `42`. Keep the default single
worker so only one process owns the gRPC port.
