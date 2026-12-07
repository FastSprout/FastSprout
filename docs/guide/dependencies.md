# Dependencies

`@action(dependencies=[Depends(check), ...])` runs dependencies in order
before the action body. An exception stops the call. Dependencies can use
the action's arguments by name and request other dependencies with `Depends`.

Set `Service.dependencies` to run checks before every public async action.
Pass `dependencies=[...]` to the Service constructor to override them for
one instance.

For a function decorated with `@action`, `check.dependency` is shorthand for
`Depends(check)`. It also works for that function assigned to a Service,
as in `checks.access.dependency` below. For ordinary Service methods and
`Action` instances, use `Depends(...)`.

The example attaches access and content checks to both operations. Try an
empty document: the content check stops the call before `publish` runs.

```{.python}
--8<-- "examples/actions/02_action_group/01_service/03_dependencies.py"
```

Save the example as `dependencies.py` and run it:

```bash
python -m pip install 'fastsprout[standard]'
python dependencies.py
```
