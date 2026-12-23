# 16. Oauth2 Password Forms

<!-- example-source: examples/interfaces/rest/10_security/16_oauth2_password_forms.py -->

Compare OAuth2 password forms with and without a required grant type.

The forms validate input; the application must authenticate the user.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/10_security/16_oauth2_password_forms.py"
```

## Result

```text
{'username': 'reader'}
422
{'username': 'reader'}
```
