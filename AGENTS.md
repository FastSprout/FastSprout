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

## Framework errors

- Use `FastSproutError` for configuration failures detected by the framework.
  Include the expected and actual types for incompatible provider results.
  Add a subclass only when callers need to handle the failure separately.
