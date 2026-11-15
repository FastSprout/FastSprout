# Tasks

The previous Boot.include/run(adapter) contract is superseded. Completion below records checks of the revised source in an isolated snapshot of the committed baseline plus this increment; unstaged runtime prototypes are excluded.

## 1. Revise and verify the composition contracts

- [x] 1.1 Specify the smallest structural adapter contract for inspectable module selection and asynchronous execution, constructor composition typing, and Boot lifecycle/CLI result typing; defined read-only modules, variadic include, async adapter execution, and Boot run returning None without a second registration/execution system.
- [x] 1.2 Revise Bootable and related public contracts for adapter.include(*modules), Boot(*adapters), and parameterless async run; removed Boot.include, added structural Adapterable, retained minimal Hostable.active/get, and verified lightweight public imports in isolation.
- [x] 1.3 Replace the old typing fixtures with structural composition tests covering single and heterogeneous unpacked module selections, invalid modules/adapters, precise facade access, and rejection of Boot.include and run(adapter); both mypy and basedpyright pass in the isolated source snapshot.
- [x] 1.4 Verify the isolated revised contract code with relevant Boot/modular tests, Ruff, Pylint, mypy, basedpyright, type completeness, import contracts, and public imports that leave implementations unloaded; 11 tests pass, Boot type completeness is 100%, and all 13 import contracts are kept.
- [x] 1.5 Validate the revised specification with OpenSpec --strict and stage it with matching revised code only; the 15-file stage contains the contracts, typing tests, matching change, and updated context, with all nine source/test blobs matching the isolated tested snapshot and the deferred roadmap outside the index.

- [x] 1.6 Keep settings ownership in the module: Boot and adapter APIs reject separate settings arguments. Moduleable.settings and structural fixtures now expose optional settings instances, retaining exact settings types and heterogeneous adapter selections including modules without settings; both checkers pass.

- [x] 1.7 Simplify Module to Module(Facade, settings) with settings: S | None = None; retain the exact instance or None and remove settings_factory/create_settings. All 13 isolated Boot/modular tests pass, covering required values, independent declarations, passive construction, precise optional types, and rejected settings classes. Ruff, Pylint, mypy, basedpyright, 100% Boot/modular type completeness, all 13 import contracts, strict OpenSpec validation, and exact stage/snapshot comparison pass; unrelated configure/lifespan prototypes remain unstaged.

- [x] 1.8 Add optional Module.configure using the existing DependencyInjector and a structural read-only contract. All 13 isolated Boot/modular tests verify passive declaration/help, typed callbacks, and native group/use-case composition with independent explicit settings. Ruff, Pylint, mypy, basedpyright, 100% Boot/modular type completeness, all 13 import contracts, strict OpenSpec validation, and exact stage/snapshot comparison pass. Matching code/specs are staged; Boot activation and lifespan prototypes remain outside the stage.

## Workflow follow-up

- Review the matching contract code and specification together. Commit, push, and archival require separate instructions; runtime and concrete adapter implementations remain subsequent increments under epic #65.
