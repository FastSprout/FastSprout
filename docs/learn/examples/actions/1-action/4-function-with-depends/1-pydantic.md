# 1. Pydantic

<!-- example-source: examples/actions/01_action/04_function_with_depends/01_pyd.py -->

Inject HeroPower into a function action that uses BaseSchema objects.

## Source

```{.python}
--8<-- "examples/actions/01_action/04_function_with_depends/01_pyd.py"
```

## Result

```text
HeroOut: name='Batman' power=HeroPowerSchema(value='Money')
```
