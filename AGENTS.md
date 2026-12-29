# Repository agent instructions

## First principle

Measure FastSprout by how much repetitive code application developers can
leave out. Keep business rules in the application, independent of the framework
and the interface that invokes them. FastSprout owns integration, bookkeeping
and lifecycle. Before adding an API, show which repeated work it removes and
verify that a second interface can reuse the same business logic unchanged.

## Context management

- For multi-step tasks, keep the current state in `.codex_state.md` at the
  repository root, including completed steps, changed files, and exact errors.
- Before or after context compaction, read `.codex_state.md` first when it exists.
- Filter large files and logs rather than printing them in full.

## Ponytail and Anti Slop

- Apply the `ponytail:ponytail` skill at the **ultra** level to every coding
  task, including reviews and architecture decisions. Question whether each
  change is needed, prefer the smallest complete behavior, and split work into
  independently usable steps. Review the actual staged diff against these rules;
  a small public API does not justify a large unexamined implementation.
- Load the `antislop` core skill for every task and apply its instructions to UI
  work. Use the relevant Anti Slop companion skills when their scope applies.
- The user's explicit instructions take precedence over skill defaults.

## Framework purpose and ergonomics

- Derive repeated registries and classifications from their existing source of
  truth when they encode the same information. Do not maintain parallel lists
  that must be updated together; keep explicit mappings for independent meaning.
  Test naming conventions for collisions and user-defined declarations.
- A module needs a facade only when it exposes capabilities to other modules.
  Exposing an action through REST or another interface must not require adding
  it to a facade or make it public to other modules. Do not introduce facade
  boilerplate solely to start an application or run an example. Use
  `Module.from_namespace(__name__)` for a standalone interface example.
- Starting a module runs all of its actions declared for the selected
  interfaces. The framework discovers these declarations and maintains the
  module's registry; users must not register each action a second time. A
  facade is explicit and optional, and exposes only what other modules need.
  Interface exposure alone does not publish an action to other modules. If an
  action is exposed through both paths, both use the same module-owned instance.
- A module facade exposes public capabilities; it must not implement business
  actions as its own methods. Put actions and services in separate objects and
  expose them as facade fields. The same rule applies to examples and tests,
  except tests that explicitly verify the rejection of invalid facades.
- Name service classes with a `Service` suffix, for example `ItemsService`.
  Pylint checks this with `service-class-name`. Common derives kebab-case
  segments without the suffix, so REST uses `/item-model` for `ItemModelService`.
- Do not require people, AI-generated code, or generators to add boilerplate
  solely to accommodate framework internals. For example, action groups must
  not need manual `__weakref__` declarations for module lifecycle tracking.
- Use `from fastsprout.core import Path` for file inputs and downloads.
  Declare a single upload as `file: Path`. Use a `BaseSchema` when a request
  also needs other fields. Keep `UploadFile` inside the REST implementation.
  Use DataF for chunked file access.
- Assess designs from the caller's perspective, including ordinary Python
  classes, typing, object identity, and compatibility. Explain unavoidable
  restrictions or observable changes before asking for a design decision.

## FastSprout.dev documentation

- Generate API reference and code snippets from the source for that version at
  build time. Publish them as part of the static site.
- The published site must not fetch source files from GitLab, GitHub, or a
  repository mirror. Readers must not need to clone or download the repository
  to read the docs or run a documented example. Use published packages or
  include the files needed to run the example in the published docs.
- Repository links are optional pointers to source, not a required step.

## Examples

- When an example needs a facade, declare its groups as typed fields. Declare
  class actions and nested groups as dependencies, such as
  `items: Items = Depends()`, so FastSprout constructs them.
- Follow the numbered, runnable examples already in the relevant layer. Keep
  each example focused on one feature, with a short docstring, concrete types,
  a `main()` that uses the feature, and output readers can compare. Keep
  exhaustive edge cases in tests.
- For example, `examples/actions/02_action_group/01_service/01_class/01_standard.py`
  declares a service, calls it from `main()`, and prints the result.
  Include generated documentation and update the example index when adding an
  example.
- Group related examples in numbered directories, with numbered, descriptive
  files. Keep independent demonstrations in separate files, as in:

  ```text
  examples/actions/
    02_action_group/
      01_service/
        01_class/
          01_standard.py
          02_composite.py
        02_decorator/
          01_standard.py
          02_composite.py
  ```

  For example, a small runnable example can look like this:

  ```python
  """Use typed fields on a dataclass."""

  from fastsprout.core.decorators import typed_dataclass
  from fastsprout.core.fields import Field


  @typed_dataclass
  class Point:
      x: Field[int]
      y: Field[int]


  def main() -> None:
      point = Point(x=1, y=2)
      print(point)


  if __name__ == "__main__":
      main()
  ```

  Define the required types in the example itself. Show the actual result in
  the generated docs so readers can run and compare it.

## Framework errors

- Use `FastSproutError` for configuration failures detected by the framework.
  Include the expected and actual types for incompatible provider results.
  Add a subclass only when callers need to handle the failure separately.
