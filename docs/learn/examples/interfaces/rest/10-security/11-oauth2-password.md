# 11. Oauth2 Password

<!-- example-source: examples/interfaces/rest/10_security/11_oauth2_password.py -->

Require an OAuth2 bearer token and declare its scope.

Validate tokens and granted scopes with your identity provider; this example
uses a demo token.

[Run this example](../../../../../guide/rest.md#run-an-example).

## Source

```{.python}
--8<-- "examples/interfaces/rest/10_security/11_oauth2_password.py"
```

## Result

```text
{'name': 'account'}
401
```
