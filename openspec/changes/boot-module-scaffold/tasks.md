## Implementation

- [x] Generate a typed module from the Boot Typer CLI using selected Python, layers and dependencies.
- [x] Verify runtime tests, imports, typing, builds and hooks on independently generated packages. Refresh the checked-in A/B lockfiles when FastSprout adds optional tooling extras without enabling those extras in the examples.
- [x] Measure framework Python coverage separately from rendered template test coverage.
- [x] Verify optional docs and settings exports, without exposing application environment values.
- [x] Validate the generated GitLab and GitHub workflows and local job equivalents.
- [x] Run remote GitLab acceptance. [Pipeline 4780](https://gitlab.3dcra.eu/i.bahlai/fastsprout-ci-acceptance-20261206-103904/-/pipelines/4780) passed quality, all six tests, and package builds. [Pipeline 4781](https://gitlab.3dcra.eu/i.bahlai/fastsprout-ci-acceptance-20261206-103904/-/pipelines/4781) rejected the deliberate price regression. GitHub remote execution was skipped by request.
