# Tasks

## 1. Decide ownership (FST-189)

- [ ] 1.1 Document Service, DataS, Action, Workflow, DataR and backend responsibilities. Compare a joined query with a separate read model using the same two entities.
- [ ] 1.2 Decide whether aggregate ownership needs annotations. Record allowed edges, publication and facade boundaries, and which violations warrant warnings or errors.

## 2. Check the approved rules (FST-51)

- [ ] 2.1 Add dev.rules diagnostics for the approved edges. Test valid workflow composition and invalid dependencies without a blanket ban on action calls.
- [ ] 2.2 Run the rules in CI and verify error locations and severity against both fixtures.
