# Repository agent instructions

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

- A module facade exposes public capabilities; it must not implement business
  actions as its own methods. Put actions and services in separate objects and
  expose them as facade fields. The same rule applies to examples and tests,
  except tests that explicitly verify the rejection of invalid facades.
- FastSprout exists to make application development easier. The framework owns
  its bookkeeping, lifecycle, and integration details.
- Do not require people, AI-generated code, or generators to add boilerplate
  solely to accommodate framework internals. For example, action groups must
  not need manual `__weakref__` declarations for module lifecycle tracking.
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
