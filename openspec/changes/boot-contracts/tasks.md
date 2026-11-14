# Tasks

The previous Boot.include/run(adapter) contract is superseded. Completion below records checks of the revised source in an isolated snapshot of the committed baseline plus this increment; unstaged runtime prototypes are excluded.

## 1. Revise and verify the composition contracts

- [x] 1.1 Specify the smallest structural adapter contract for inspectable module selection and asynchronous execution, constructor composition typing, and Boot lifecycle/CLI result typing; defined read-only modules, variadic include, async adapter execution, and Boot run returning None without a second registration/execution system.
- [x] 1.2 Revise Bootable and related public contracts for adapter.include(*modules), Boot(*adapters), and parameterless async run; removed Boot.include, added structural Adapterable, retained minimal Hostable.active/get, and verified lightweight public imports in isolation.
- [x] 1.3 Replace the old typing fixtures with structural composition tests covering single and heterogeneous unpacked module selections, invalid modules/adapters, precise facade access, and rejection of Boot.include and run(adapter); both mypy and basedpyright pass in the isolated source snapshot.
- [x] 1.4 Verify the isolated revised contract code with relevant Boot/modular tests, Ruff, Pylint, mypy, basedpyright, type completeness, import contracts, and public imports that leave implementations unloaded; 11 tests pass, Boot type completeness is 100%, and all 13 import contracts are kept.
- [x] 1.5 Validate the revised specification with OpenSpec --strict and stage it with matching revised code only; the 15-file stage contains the contracts, typing tests, matching change, and updated context, with all nine source/test blobs matching the isolated tested snapshot and the deferred roadmap outside the index.

## Workflow follow-up

- Review the matching contract code and specification together. Commit, push, and archival require separate instructions; runtime and concrete adapter implementations remain subsequent increments under epic #65.
